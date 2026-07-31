"""Collect and validate the disjoint 4h universe for momentum research.

This is a data-only workflow. It never changes strategy parameters, paper/live
state, execution authorization, or exchange orders. Candle and funding fetches
are resumable and the fixed momentum replay is invoked only after QA passes.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
INFO_URL = "https://api.hyperliquid.xyz/info"
EXISTING_UNIVERSE = {
    "AAVE", "BTC", "ETH", "NEAR", "ONDO", "SOL", "SUI", "UNI", "XRP", "KBONK"
}
INTERVAL_MS = 4 * 60 * 60 * 1000
REQUIRED_COINS = 10
REQUIRED_COMMON_BARS = 5_000
MIN_COLLECTION_BARS = 4_000
FUNDING_TOLERANCE_MS = INTERVAL_MS


def _read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    _replace_with_retry(temporary, path)


def _write_compact_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    _replace_with_retry(temporary, path)


def _replace_with_retry(source: Path, target: Path) -> None:
    for attempt in range(6):
        try:
            source.replace(target)
            return
        except PermissionError:
            if attempt >= 5:
                raise
            time.sleep(0.5 * (2 ** attempt))


class PacingClient:
    def __init__(self, *, pace_seconds: float, retries: int, backoff_seconds: float, backoff_max: float):
        self.pace_seconds = max(float(pace_seconds), 0.0)
        self.retries = max(int(retries), 0)
        self.backoff_seconds = max(float(backoff_seconds), 0.0)
        self.backoff_max = max(float(backoff_max), self.backoff_seconds)
        self.last_request = 0.0

    def post(self, payload):
        last_error = None
        for attempt in range(self.retries + 1):
            elapsed = time.monotonic() - self.last_request
            if elapsed < self.pace_seconds:
                time.sleep(self.pace_seconds - elapsed)
            request = Request(
                INFO_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "User-Agent": "research-data-collector/1"},
            )
            self.last_request = time.monotonic()
            try:
                with urlopen(request, timeout=45) as response:
                    return json.load(response)
            except HTTPError as error:
                last_error = error
                retry_after = error.headers.get("Retry-After") if error.headers else None
                retryable = error.code == 429 or error.code >= 500
                if not retryable or attempt >= self.retries:
                    raise
                delay = self.backoff_seconds * (2 ** attempt)
                try:
                    delay = max(delay, float(retry_after)) if retry_after else delay
                except ValueError:
                    pass
                time.sleep(min(delay, self.backoff_max))
            except (URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt >= self.retries:
                    raise
                time.sleep(min(self.backoff_seconds * (2 ** attempt), self.backoff_max))
        raise RuntimeError(f"request failed: {last_error}")


def _candle_rows(payload):
    return [
        {
            "time": int(row["t"]),
            "open": float(row["o"]),
            "high": float(row["h"]),
            "low": float(row["l"]),
            "close": float(row["c"]),
            "volume": float(row["v"]),
        }
        for row in payload
    ]


def _state_paths(output_dir: Path):
    return {
        "state": output_dir / "state.json",
        "candles": output_dir / "candles",
        "funding": output_dir / "funding",
        "meta": output_dir / "meta.json",
        "qa": output_dir / "qa_report.json",
    }


def _load_or_init(paths, *, end_ms, args):
    state = _read_json(paths["state"], None)
    if state is not None:
        return state
    state = {
        "schema_version": 1,
        "research_id": "cross_sectional_momentum_unseen_4h",
        "execution_authorized": False,
        "existing_universe": sorted(EXISTING_UNIVERSE),
        "collection_end_ms": int(end_ms),
        "interval_ms": INTERVAL_MS,
        "required_coins": REQUIRED_COINS,
        "required_common_bars": REQUIRED_COMMON_BARS,
        "min_collection_bars": MIN_COLLECTION_BARS,
        "request_contract": {
            "pace_seconds": args.pace_seconds,
            "retries": args.retries,
            "backoff_seconds": args.backoff_seconds,
            "backoff_max": args.backoff_max,
        },
        "ranking": [],
        "coins": {},
        "funding": {},
        "qa": None,
    }
    _write_json(paths["state"], state)
    return state


def _refresh_ranking(client, state):
    if state["ranking"]:
        legacy_lowercase = {"KSHIB", "KPEPE", "KNEIRO", "KLUNC", "KFLOKI"}
        for row in state["ranking"]:
            if "api_coin" not in row:
                row["api_coin"] = "k" + row["coin"][1:] if row["coin"] in legacy_lowercase else row["coin"]
        return
    meta, contexts = client.post({"type": "metaAndAssetCtxs"})
    ranking = []
    for asset, context in zip(meta["universe"], contexts):
        if asset.get("isDelisted", False):
            continue
        name = str(asset["name"]).upper()
        if name in EXISTING_UNIVERSE:
            continue
        ranking.append({
            "coin": name,
            "api_coin": str(asset["name"]),
            "day_notional_volume": float(context.get("dayNtlVlm") or 0.0),
            "is_delisted": False,
        })
    ranking.sort(key=lambda row: (-row["day_notional_volume"], row["coin"]))
    for index, row in enumerate(ranking, start=1):
        row["disjoint_rank"] = index
    state["ranking"] = ranking


def _collect_candles(client, state, paths):
    end_ms = state["collection_end_ms"]
    start_ms = end_ms - 5 * 366 * 86_400_000
    completed = 0
    for row in state["ranking"]:
        coin = row["coin"]
        status = state["coins"].get(coin, {}).get("status")
        if status == "candle_complete":
            completed += 1
            if completed >= REQUIRED_COINS:
                break
            continue
        if status == "insufficient_history":
            continue
        if completed >= REQUIRED_COINS:
            break
        print(f"candle {coin}: request rank={row['disjoint_rank']}", flush=True)
        try:
            rows = _candle_rows(client.post({
                "type": "candleSnapshot",
                "req": {"coin": row["api_coin"], "interval": "4h", "startTime": start_ms, "endTime": end_ms},
            }))
        except Exception as error:
            state["coins"][coin] = {"status": "request_failed", "error": repr(error)}
            _write_json(paths["state"], state)
            raise
        timestamps = [row["time"] for row in rows]
        if len(rows) < MIN_COLLECTION_BARS:
            state["coins"][coin] = {"status": "insufficient_history", "bars": len(rows)}
            _write_json(paths["state"], state)
            print(f"candle {coin}: insufficient bars={len(rows)}", flush=True)
            continue
        if len(timestamps) != len(set(timestamps)):
            raise RuntimeError(f"duplicate candle timestamps for {coin}")
        _write_json(paths["candles"] / f"{coin}.json", rows)
        state["coins"][coin] = {"status": "candle_complete", "bars": len(rows)}
        _write_json(paths["state"], state)
        completed += 1
        print(f"candle {coin}: saved bars={len(rows)} ({completed}/{REQUIRED_COINS})", flush=True)
    if completed != REQUIRED_COINS:
        raise RuntimeError(f"only {completed}/{REQUIRED_COINS} disjoint coins have sufficient history")


def _collect_funding(client, state, paths):
    selected = sorted(
        coin for coin, row in state["coins"].items() if row.get("status") == "candle_complete"
    )[:REQUIRED_COINS]
    api_names = {row["coin"]: row.get("api_coin", row["coin"]) for row in state["ranking"]}
    for coin in selected:
        candles = _read_json(paths["candles"] / f"{coin}.json", [])
        target_end = int(candles[-1]["time"])
        rows = _read_json(paths["funding"] / f"{coin}.json", [])
        cursor = int(rows[-1]["time"]) + 1 if rows else int(candles[0]["time"])
        while cursor <= target_end:
            print(f"funding {coin}: from={cursor}", flush=True)
            page = client.post({"type": "fundingHistory", "coin": api_names[coin], "startTime": cursor, "endTime": target_end})
            if not page:
                break
            rows.extend({
                "time": int(item["time"]),
                "funding_rate": float(item["fundingRate"]),
                "premium": float(item.get("premium") or 0.0),
            } for item in page)
            _write_compact_json(paths["funding"] / f"{coin}.json", rows)
            next_cursor = int(page[-1]["time"]) + 1
            if next_cursor <= cursor or len(page) < 500:
                break
            cursor = next_cursor
        last = max((int(item["time"]) for item in rows), default=0)
        if last < target_end - FUNDING_TOLERANCE_MS:
            raise RuntimeError(f"incomplete funding for {coin}: last={last}, target={target_end}")
        state["funding"][coin] = {"status": "complete", "rows": len(rows), "last_time": last}
        _write_json(paths["state"], state)


def _build_outputs(state, paths, output_fixture, output_funding, output_meta, client):
    selected = sorted(
        coin for coin, row in state["coins"].items() if row.get("status") == "candle_complete"
    )[:REQUIRED_COINS]
    data = {coin: _read_json(paths["candles"] / f"{coin}.json", []) for coin in selected}
    common = sorted(set.intersection(*(set(int(row["time"]) for row in rows) for rows in data.values())))
    if len(common) < REQUIRED_COMMON_BARS:
        raise RuntimeError(f"only {len(common)} common bars; need {REQUIRED_COMMON_BARS}")
    common = common[-REQUIRED_COMMON_BARS:]
    common_set = set(common)
    fixture = {
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "venue": "hyperliquid",
        "interval": "4h",
        "execution_authorized": False,
        "selection": {
            "rule": "current day-notional volume, active non-delisted, minimum history",
            "excluded_universe": sorted(EXISTING_UNIVERSE),
            "selected_universe": selected,
            "ranking": state["ranking"],
        },
        "data": {
            coin: [row for row in data[coin] if int(row["time"]) in common_set]
            for coin in selected
        },
    }
    _write_json(output_fixture, fixture)
    funding_manifest = {
        "schema_version": 1,
        "generated_at": fixture["generated_at"],
        "venue": "hyperliquid",
        "source_fixture": str(output_fixture),
        "data_directory": str(paths["funding"]),
        "completed_coins": selected,
    }
    _write_json(output_funding, funding_manifest)
    meta_payload, contexts = client.post({"type": "metaAndAssetCtxs"})
    by_name = {str(asset["name"]).upper(): (asset, context) for asset, context in zip(meta_payload["universe"], contexts)}
    assets = {}
    for coin in selected:
        asset, context = by_name.get(coin, (None, None))
        if asset is None or asset.get("isDelisted", False):
            raise RuntimeError(f"missing or delisted metadata for {coin}")
        assets[coin] = {
            "is_delisted": False,
            "sz_decimals": int(asset["szDecimals"]),
            "mark_price": float(context["markPx"]),
        }
    _write_json(output_meta, {"schema_version": 1, "venue": "hyperliquid", "assets": assets})
    return fixture, funding_manifest, assets


def qa(fixture, funding_manifest, assets, funding_dir):
    data = fixture["data"]
    coins = sorted(data)
    timestamps = {coin: [int(row["time"]) for row in data[coin]] for coin in coins}
    sets = {coin: set(values) for coin, values in timestamps.items()}
    common = set.intersection(*sets.values())
    gaps = {
        coin: sorted({b - a for a, b in zip(values, values[1:])})
        for coin, values in timestamps.items()
    }
    funding_rows = {
        coin: _read_json(Path(funding_dir) / f"{coin}.json", []) for coin in coins
    }
    checks = {
        "exactly_ten_coins": len(coins) == REQUIRED_COINS,
        "zero_overlap": not (set(coins) & EXISTING_UNIVERSE),
        "five_thousand_common_bars": len(common) == REQUIRED_COMMON_BARS,
        "identical_timestamps": len({tuple(values) for values in timestamps.values()}) == 1,
        "no_duplicate_timestamps": all(len(values) == len(set(values)) for values in timestamps.values()),
        "no_four_hour_gaps": all(set(values) == {INTERVAL_MS} for values in gaps.values()),
        "funding_all_present": all(bool(funding_rows[coin]) for coin in coins),
        "funding_through_final_bar": all(
            max(int(row["time"]) for row in funding_rows[coin])
            >= timestamps[coin][-1] - FUNDING_TOLERANCE_MS
            for coin in coins
        ),
        "metadata_complete": all(coin in assets and "sz_decimals" in assets[coin] for coin in coins),
        "all_active": all(not assets[coin]["is_delisted"] for coin in coins),
    }
    return {
        "research_id": "cross_sectional_momentum_unseen_4h",
        "execution_authorized": False,
        "qa_status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "coins": coins,
        "common_bars": len(common),
        "bars_by_coin": {coin: len(values) for coin, values in timestamps.items()},
        "funding_rows": {coin: len(funding_rows[coin]) for coin in coins},
        "gaps_by_coin": gaps,
        "blockers": [name for name, passed in checks.items() if not passed],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/clean_room/cross_sectional_momentum_unseen_4h_collection")
    parser.add_argument("--fixture", default="data/clean_room/cross_sectional_momentum_unseen_4h.json")
    parser.add_argument("--funding-output", default="data/clean_room/cross_sectional_momentum_unseen_4h_funding.json")
    parser.add_argument("--meta-output", default="data/clean_room/cross_sectional_momentum_unseen_4h_meta.json")
    parser.add_argument("--report-output", default="data/research_artifacts/cross_sectional_momentum_unseen_4h_replay_2026-07-31.json")
    parser.add_argument("--pace-seconds", type=float, default=3.0)
    parser.add_argument("--retries", type=int, default=6)
    parser.add_argument("--backoff-seconds", type=float, default=2.0)
    parser.add_argument("--backoff-max", type=float, default=60.0)
    parser.add_argument("--no-backtest", action="store_true")
    args = parser.parse_args(argv)
    client = PacingClient(
        pace_seconds=args.pace_seconds,
        retries=args.retries,
        backoff_seconds=args.backoff_seconds,
        backoff_max=args.backoff_max,
    )
    output_dir = ROOT / args.output_dir
    paths = _state_paths(output_dir)
    state = _load_or_init(paths, end_ms=int(time.time() * 1000), args=args)
    _refresh_ranking(client, state)
    _write_json(paths["state"], state)
    _collect_candles(client, state, paths)
    _collect_funding(client, state, paths)
    fixture, funding_manifest, assets = _build_outputs(
        state,
        paths,
        ROOT / args.fixture,
        ROOT / args.funding_output,
        ROOT / args.meta_output,
        client,
    )
    report = qa(fixture, funding_manifest, assets, ROOT / paths["funding"])
    _write_json(paths["qa"], report)
    state["qa"] = report
    _write_json(paths["state"], state)
    print(json.dumps(report, indent=2, sort_keys=True))
    if report["qa_status"] != "PASS":
        raise SystemExit("QA failed; fixed momentum backtest was not run")
    if args.no_backtest:
        return 0
    replay_command = [
        sys.executable,
        str(ROOT / "backtest" / "run_independent_lab.py"),
        "--fixture", str(ROOT / args.fixture),
        "--output", str(ROOT / "data/research_artifacts/cross_sectional_momentum_unseen_4h_search_2026-07-31.json"),
        "--funding-input", str(ROOT / args.funding_output),
        "--execution-replay-output", str(ROOT / args.report_output),
        "--meta-input", str(ROOT / args.meta_output),
        "--experiment", str(ROOT / "experiments/cross_sectional_momentum_4h.json"),
    ]
    print("QA passed; running frozen momentum replay", flush=True)
    return subprocess.run(replay_command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())

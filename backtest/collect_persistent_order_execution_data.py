"""Capture public trade records for persistent_order_execution_v1 only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trading_strategy.backtest.persistent_order_execution import (
    RESEARCH_ID,
    append_jsonl,
    build_collector_log,
    normalize_l2_snapshot,
    normalize_recent_trades,
    write_qa_report,
)


INFO_URL = "https://api.hyperliquid.xyz/info"


def post_info(payload: dict, *, timeout: float = 10.0, url: str = INFO_URL):
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "trading-strategy-research"},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _write_manifest(output_dir: Path, coins: tuple[str, ...], interval_seconds: float, duration_seconds: float) -> None:
    manifest = {
        "schema_version": 1,
        "research_id": RESEARCH_ID,
        "status": "collecting",
        "source": "Hyperliquid public info endpoint",
        "venue": "hyperliquid",
        "market_type": "perpetual",
        "coins": list(coins),
        "capture_mode": "bounded_rest_polling",
        "interval_seconds": interval_seconds,
        "duration_seconds": duration_seconds,
        "timezone": "UTC",
        "raw_files": ["trades.jsonl", "mid_snapshots.jsonl"],
        "derived_files": ["flow_buckets.jsonl", "event_ledger.jsonl", "qa_report.json", "event_study_report.json", "research_log.jsonl"],
        "orders_enabled": False,
        "identity_claims": False,
        "notes": [
            "REST recentTrades is a polling sample, not a complete historical tape.",
            "Exchange side is preserved as raw metadata; CVD and aggressor mapping require a separate frozen transform.",
            "This directory is isolated from order_absorption_v1, legacy data, paper, and live ledgers.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "event_ledger.jsonl").touch()


def _load_existing_trade_ids(path: Path) -> tuple[set[str], int]:
    if not path.exists():
        return set(), 0
    rows = []
    seen: set[str] = set()
    duplicate_count = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        trade_id = str(row.get("trade_id"))
        if trade_id in seen:
            duplicate_count += 1
            continue
        seen.add(trade_id)
        rows.append(row)
    if duplicate_count:
        path.write_text(
            "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows),
            encoding="utf-8",
        )
    return seen, duplicate_count


def collect_once(coins: tuple[str, ...], output_dir: Path, *, request_json=post_info, seen_trade_ids: set[str] | None = None) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "event_ledger.jsonl").touch()
    seen_trade_ids = seen_trade_ids if seen_trade_ids is not None else set()
    summaries = []
    for coin in coins:
        captured_at_ms = int(time.time() * 1000)
        count = 0
        l2_count = 0
        error = None
        status = "error"
        l2_status = "error"
        try:
            l2_payload = request_json({"type": "l2Book", "coin": coin})
            if not isinstance(l2_payload, dict) or "levels" not in l2_payload:
                raise ValueError("invalid l2Book payload")
            l2_count = append_jsonl(output_dir / "mid_snapshots.jsonl", [normalize_l2_snapshot(l2_payload, coin, captured_at_ms=captured_at_ms)])
            l2_status = "ok"
        except Exception as exc:
            error = f"l2Book: {exc}"
        try:
            payload = request_json({"type": "recentTrades", "coin": coin})
            if not isinstance(payload, list):
                raise ValueError("invalid recentTrades payload")
            records = normalize_recent_trades(payload, coin, captured_at_ms=captured_at_ms)
            new_records = [row for row in records if row["trade_id"] not in seen_trade_ids]
            seen_trade_ids.update(row["trade_id"] for row in new_records)
            count = append_jsonl(output_dir / "trades.jsonl", new_records)
            status = "ok"
        except Exception as exc:  # capture must log and continue per coin
            error = f"{error}; recentTrades: {exc}" if error else f"recentTrades: {exc}"
        summaries.append(build_collector_log(coin=coin, captured_at_ms=captured_at_ms, status=status, trade_count=count, l2_status=l2_status, l2_count=l2_count, error=error))
    append_jsonl(output_dir / "collector_log.jsonl", summaries)
    return {"research_id": RESEARCH_ID, "coins": list(coins), "cycles": summaries, "orders_enabled": False}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="collect_persistent_order_execution_data")
    parser.add_argument("--coins", default="BTC")
    parser.add_argument("--output-dir", default="data/research/persistent_order_execution_v1")
    parser.add_argument("--interval-seconds", type=float, default=5.0)
    parser.add_argument("--duration-seconds", type=float, default=0.0)
    args = parser.parse_args(argv)
    if args.interval_seconds <= 0 or args.duration_seconds < 0:
        parser.error("interval must be positive and duration must be non-negative")
    coins = tuple(sorted({coin.strip().upper() for coin in args.coins.split(",") if coin.strip()}))
    if not coins:
        parser.error("at least one coin is required")
    output_dir = Path(args.output_dir)
    prior_log_count = len((output_dir / "collector_log.jsonl").read_text(encoding="utf-8").splitlines()) if (output_dir / "collector_log.jsonl").exists() else 0
    prior_manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8")) if (output_dir / "manifest.json").exists() else {}
    _write_manifest(output_dir, coins, args.interval_seconds, args.duration_seconds)
    seen_trade_ids, repaired_duplicates = _load_existing_trade_ids(output_dir / "trades.jsonl")
    started = time.monotonic()
    cycles = 0
    while True:
        collect_once(coins, output_dir, seen_trade_ids=seen_trade_ids)
        cycles += 1
        if time.monotonic() - started >= args.duration_seconds:
            break
        time.sleep(max(0.0, args.interval_seconds - (time.monotonic() - started) % args.interval_seconds))
    manifest_path = output_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["status"] = "raw_capture_complete"
    manifest["captured_cycles"] = cycles
    manifest["captured_cycles_total"] = prior_log_count + cycles * len(coins)
    manifest["capture_runs"] = int(prior_manifest.get("capture_runs", 0)) + 1
    manifest["captured_at_ms"] = int(time.time() * 1000)
    manifest["repaired_duplicate_trade_records"] = repaired_duplicates
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"research_id": RESEARCH_ID, "output_dir": str(output_dir), "cycles": cycles, "orders_enabled": False}, sort_keys=True))
    write_qa_report(output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Deterministic flow-bucket and event-study replay for research only."""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
import sys
from statistics import mean, median
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trading_strategy.backtest.persistent_order_execution import (
    RESEARCH_ID,
    SCHEMA_VERSION,
    append_jsonl,
)


BUCKET_MS = 60_000
HORIZONS_MS = (60_000, 300_000, 900_000)
SIDE_SIGN = {"B": 1, "A": -1}
MIN_TRADE_COUNT = 3
MIN_ABS_IMBALANCE = 0.6
CONSECUTIVE_BUCKETS = 2
COST_BPS = 13.0
MIN_COMPLETED_EVENTS = 30
MAX_TARGET_LAG_MS = 30_000


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path)
    if not target.exists():
        return []
    rows = []
    for line in target.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def write_jsonl(path: str | Path, rows: list[dict[str, Any]]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def build_flow_buckets(trades: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int], dict[str, Any]] = {}
    for row in trades:
        if row.get("research_id") != RESEARCH_ID:
            continue
        timestamp = row.get("exchange_time_ms")
        side = SIDE_SIGN.get(str(row.get("exchange_side")))
        try:
            price = float(row.get("price"))
            size = float(row.get("size"))
        except (TypeError, ValueError):
            continue
        if timestamp is None or side is None or price <= 0 or size <= 0:
            continue
        bucket_start = int(timestamp) // BUCKET_MS * BUCKET_MS
        key = (str(row["coin"]).upper(), bucket_start)
        bucket = grouped.setdefault(key, {
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "record_type": "flow_bucket",
            "coin": key[0],
            "bucket_start_ms": bucket_start,
            "bucket_end_ms": bucket_start + BUCKET_MS,
            "trade_count": 0,
            "buy_volume": 0.0,
            "sell_volume": 0.0,
            "total_volume": 0.0,
            "signed_volume": 0.0,
            "notional": 0.0,
            "side_mapping": "B=+1,A=-1",
        })
        bucket["trade_count"] += 1
        bucket["total_volume"] += size
        bucket["signed_volume"] += side * size
        bucket["notional"] += price * size
        if side > 0:
            bucket["buy_volume"] += size
        else:
            bucket["sell_volume"] += size
    result = []
    for bucket in grouped.values():
        bucket["imbalance"] = bucket["signed_volume"] / bucket["total_volume"] if bucket["total_volume"] else None
        bucket["vwap"] = bucket["notional"] / bucket["total_volume"] if bucket["total_volume"] else None
        bucket["dominant_sign"] = 1 if bucket["signed_volume"] > 0 else -1 if bucket["signed_volume"] < 0 else 0
        result.append(bucket)
    return sorted(result, key=lambda row: (row["coin"], row["bucket_start_ms"]))


def detect_events(buckets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events = []
    by_coin: dict[str, list[dict[str, Any]]] = {}
    for bucket in buckets:
        by_coin.setdefault(bucket["coin"], []).append(bucket)
    for coin, rows in by_coin.items():
        rows.sort(key=lambda row: row["bucket_start_ms"])
        last_event_end = -1
        for index in range(CONSECUTIVE_BUCKETS - 1, len(rows)):
            window = rows[index - CONSECUTIVE_BUCKETS + 1:index + 1]
            signs = [row["dominant_sign"] for row in window]
            if (
                rows[index]["bucket_end_ms"] <= last_event_end
                or len(set(signs)) != 1
                or signs[0] == 0
                or any(row["trade_count"] < MIN_TRADE_COUNT or abs(row["imbalance"] or 0) < MIN_ABS_IMBALANCE for row in window)
            ):
                continue
            last_event_end = rows[index]["bucket_end_ms"]
            events.append({
                "schema_version": SCHEMA_VERSION,
                "research_id": RESEARCH_ID,
                "record_type": "flow_event",
                "coin": coin,
                "event_time_ms": rows[index]["bucket_end_ms"],
                "direction": signs[0],
                "bucket_count": CONSECUTIVE_BUCKETS,
                "bucket_start_ms": window[0]["bucket_start_ms"],
                "bucket_end_ms": rows[index]["bucket_end_ms"],
                "event_imbalance": mean(row["imbalance"] for row in window),
                "event_volume": sum(row["total_volume"] for row in window),
                "thresholds": {
                    "bucket_ms": BUCKET_MS,
                    "min_trade_count": MIN_TRADE_COUNT,
                    "min_abs_imbalance": MIN_ABS_IMBALANCE,
                    "consecutive_buckets": CONSECUTIVE_BUCKETS,
                },
            })
    return events


def _mid_index(rows: list[dict[str, Any]]) -> dict[str, tuple[list[int], list[float]]]:
    result: dict[str, list[tuple[int, float]]] = {}
    for row in rows:
        if row.get("research_id") != RESEARCH_ID:
            continue
        timestamp = row.get("exchange_time_ms")
        try:
            mid = float(row.get("mid_price"))
        except (TypeError, ValueError):
            continue
        if timestamp is not None and mid > 0:
            result.setdefault(str(row["coin"]).upper(), []).append((int(timestamp), mid))
    return {coin: ([item[0] for item in sorted(values)], [item[1] for item in sorted(values)]) for coin, values in result.items()}


def _previous_mid(index: tuple[list[int], list[float]], target_ms: int) -> float | None:
    timestamps, prices = index
    position = bisect_right(timestamps, target_ms) - 1
    return prices[position] if position >= 0 else None


def _next_mid(index: tuple[list[int], list[float]], target_ms: int) -> float | None:
    timestamps, prices = index
    position = bisect_left(timestamps, target_ms)
    if position >= len(prices) or timestamps[position] - target_ms > MAX_TARGET_LAG_MS:
        return None
    return prices[position]


def attach_outcomes(events: list[dict[str, Any]], mids: dict[str, tuple[list[int], list[float]]]) -> list[dict[str, Any]]:
    rows = []
    for event in events:
        index = mids.get(event["coin"])
        row = dict(event)
        entry = _previous_mid(index, event["event_time_ms"]) if index else None
        row["entry_mid"] = entry
        row["outcomes"] = {}
        for horizon_ms in HORIZONS_MS:
            target = _next_mid(index, event["event_time_ms"] + horizon_ms) if index else None
            horizon = f"{horizon_ms // 60_000}m"
            raw_bps = ((target / entry) - 1) * 10_000 if entry and target else None
            signed_bps = raw_bps * event["direction"] if raw_bps is not None else None
            row["outcomes"][horizon] = {
                "target_mid": target,
                "raw_return_bps": raw_bps,
                "signed_return_bps": signed_bps,
                "net_return_bps": signed_bps - COST_BPS if signed_bps is not None else None,
                "available": signed_bps is not None,
            }
        row["complete"] = bool(entry) and all(item["available"] for item in row["outcomes"].values())
        rows.append(row)
    return rows


def _baseline(buckets: list[dict[str, Any]], mids: dict[str, tuple[list[int], list[float]]]) -> dict[str, Any]:
    values: dict[str, list[float]] = {f"{h // 60_000}m": [] for h in HORIZONS_MS}
    for bucket in buckets:
        index = mids.get(bucket["coin"])
        entry = _previous_mid(index, bucket["bucket_end_ms"]) if index else None
        if not entry or bucket["dominant_sign"] == 0:
            continue
        for horizon_ms in HORIZONS_MS:
            target = _next_mid(index, bucket["bucket_end_ms"] + horizon_ms) if index else None
            if target:
                values[f"{horizon_ms // 60_000}m"].append((target / entry - 1) * 10_000 * bucket["dominant_sign"])
    return {key: {"count": len(items), "mean_signed_return_bps": mean(items) if items else None, "median_signed_return_bps": median(items) if items else None} for key, items in values.items()}


def build_report(output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    trades = read_jsonl(root / "trades.jsonl")
    mids = read_jsonl(root / "mid_snapshots.jsonl")
    buckets = build_flow_buckets(trades)
    events = detect_events(buckets)
    ledger = attach_outcomes(events, _mid_index(mids))
    report = {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "event_study_report",
        "hypothesis": "persistent one-sided flow increases short-horizon continuation",
        "parameters": {
            "bucket_ms": BUCKET_MS,
            "horizons_ms": list(HORIZONS_MS),
            "side_mapping": "B=+1,A=-1",
            "min_trade_count": MIN_TRADE_COUNT,
            "min_abs_imbalance": MIN_ABS_IMBALANCE,
            "consecutive_buckets": CONSECUTIVE_BUCKETS,
            "cost_bps_round_trip": COST_BPS,
            "minimum_completed_events": MIN_COMPLETED_EVENTS,
            "max_target_lag_ms": MAX_TARGET_LAG_MS,
        },
        "counts": {
            "trades": len(trades),
            "mid_snapshots": len(mids),
            "flow_buckets": len(buckets),
            "events": len(ledger),
            "complete_events": sum(1 for row in ledger if row["complete"]),
        },
        "coverage": {
            "trade_coins": sorted({row.get("coin") for row in trades if row.get("coin")}),
            "mid_coins": sorted({row.get("coin") for row in mids if row.get("coin")}),
        },
        "baseline": _baseline(buckets, _mid_index(mids)),
        "outcomes": {
            horizon: {
                "count": sum(1 for row in ledger if row["outcomes"][horizon]["available"]),
                "mean_signed_return_bps": mean([row["outcomes"][horizon]["signed_return_bps"] for row in ledger if row["outcomes"][horizon]["available"]]) if any(row["outcomes"][horizon]["available"] for row in ledger) else None,
                "mean_net_return_bps": mean([row["outcomes"][horizon]["net_return_bps"] for row in ledger if row["outcomes"][horizon]["available"]]) if any(row["outcomes"][horizon]["available"] for row in ledger) else None,
            }
            for horizon in [f"{h // 60_000}m" for h in HORIZONS_MS]
        },
        "decision": "KEEP-RESEARCH" if sum(1 for row in ledger if row["complete"]) >= MIN_COMPLETED_EVENTS else "HOLD",
        "limitations": [
            "This result is research-only and cannot authorize paper/live execution.",
            "REST capture is not a complete historical tape; short samples are underpowered.",
            "B/A side mapping is an explicit transform assumption and must be validated before promotion.",
        ],
    }
    write_jsonl(root / "flow_buckets.jsonl", buckets)
    write_jsonl(root / "event_ledger.jsonl", ledger)
    (root / "event_study_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    append_jsonl(root / "research_log.jsonl", [{
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "event_study_decision",
        "decision": report["decision"],
        "counts": report["counts"],
        "orders_enabled": False,
    }])
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="persistent_order_execution_event_study")
    parser.add_argument("--input-dir", default="data/research/persistent_order_execution_v1")
    args = parser.parse_args(argv)
    report = build_report(Path(args.input_dir))
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Build completeness-aware 1m/5m/15m data buckets from Phase 2A raw files.

This is a data-quality transform only. It does not create leader events,
transition events, predictions, or strategy signals.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

BUCKETS = (1, 5, 15)


def _read(path):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _bucket_start(timestamp_ms, minutes):
    width = minutes * 60_000
    return int(timestamp_ms // width * width)


def build_buckets(input_dir, output_dir=None, bucket_minutes=BUCKETS):
    root = Path(input_dir)
    output_root = Path(output_dir or root)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8")) if (root / "manifest.json").exists() else {}
    trades = _read(root / "trades.jsonl")
    contexts = _read(root / "asset_context.jsonl")
    bbo = _read(root / "bbo.jsonl")
    events = _read(root / "collector_events.jsonl")
    side_validated = bool(manifest.get("aggressor_side_runtime_validated"))
    gap_rows = [row for row in events if row.get("event_type") in ("gap_open", "disconnect")]
    symbols = sorted({row.get("symbol") for row in trades + contexts + bbo if row.get("symbol")})
    results = {}
    for minutes in bucket_minutes:
        buckets = {}
        for row in trades:
            timestamp = row.get("exchange_timestamp_ms")
            if timestamp is None or not row.get("symbol"):
                continue
            key = (row["symbol"], _bucket_start(int(timestamp), minutes))
            bucket = buckets.setdefault(key, {"trades": [], "contexts": [], "bbo": []})
            bucket["trades"].append(row)
        for row in contexts:
            timestamp = row.get("exchange_timestamp_ms") or row.get("local_capture_timestamp_ms")
            if timestamp is None or not row.get("symbol"):
                continue
            key = (row["symbol"], _bucket_start(int(timestamp), minutes))
            buckets.setdefault(key, {"trades": [], "contexts": [], "bbo": []})["contexts"].append(row)
        for row in bbo:
            timestamp = row.get("exchange_timestamp_ms") or row.get("local_capture_timestamp_ms")
            if timestamp is None or not row.get("symbol"):
                continue
            key = (row["symbol"], _bucket_start(int(timestamp), minutes))
            buckets.setdefault(key, {"trades": [], "contexts": [], "bbo": []})["bbo"].append(row)
        output = []
        for (symbol, start), parts in sorted(buckets.items()):
            end = start + minutes * 60_000
            trade_rows = parts["trades"]
            context_rows = sorted(parts["contexts"], key=lambda row: row.get("local_capture_timestamp_ms") or 0)
            bbo_rows = parts["bbo"]
            buy_quantity = sum(_number(row.get("quantity")) or 0 for row in trade_rows if row.get("raw_side") == "B") if side_validated else None
            sell_quantity = sum(_number(row.get("quantity")) or 0 for row in trade_rows if row.get("raw_side") == "A") if side_validated else None
            signed_quantity = (buy_quantity - sell_quantity) if side_validated else None
            latest_context = context_rows[-1] if context_rows else None
            latest_bbo = sorted(bbo_rows, key=lambda row: row.get("local_capture_timestamp_ms") or 0)[-1] if bbo_rows else None
            context_time = latest_context.get("local_capture_timestamp_ms") if latest_context else None
            context_age = end - context_time if context_time is not None else None
            reason = []
            if not trade_rows:
                reason.append("no_trade_records")
            if latest_context is None:
                reason.append("missing_context")
            elif context_age is not None and context_age > minutes * 60_000:
                reason.append("stale_context")
            if not bbo_rows:
                reason.append("missing_bbo")
            if gap_rows:
                reason.append("known_stream_gap_overlap_requires_review")
            timestamp_confidence = "High" if trade_rows and latest_context and latest_context.get("exchange_timestamp_available") and not gap_rows else "Medium" if trade_rows and latest_context else "Low"
            output.append({
                "schema_version": 1,
                "record_type": "derived_completeness_bucket",
                "venue": "hyperliquid",
                "symbol": symbol,
                "bucket_start_ms": start,
                "bucket_end_ms": end,
                "bucket_minutes": minutes,
                "expected_coverage": minutes * 60_000,
                "actual_coverage": (max((row.get("exchange_timestamp_ms") or row.get("local_capture_timestamp_ms") for row in trade_rows), default=start) - min((row.get("exchange_timestamp_ms") or row.get("local_capture_timestamp_ms") for row in trade_rows), default=start)) if trade_rows else 0,
                "trade_count": len(trade_rows),
                "first_trade_exchange_timestamp_ms": min((row.get("exchange_timestamp_ms") for row in trade_rows if row.get("exchange_timestamp_ms") is not None), default=None),
                "last_trade_exchange_timestamp_ms": max((row.get("exchange_timestamp_ms") for row in trade_rows if row.get("exchange_timestamp_ms") is not None), default=None),
                "first_trade_capture_timestamp_ms": min((row.get("local_capture_timestamp_ms") for row in trade_rows if row.get("local_capture_timestamp_ms") is not None), default=None),
                "last_trade_capture_timestamp_ms": max((row.get("local_capture_timestamp_ms") for row in trade_rows if row.get("local_capture_timestamp_ms") is not None), default=None),
                "buy_aggressor_quantity": buy_quantity,
                "sell_aggressor_quantity": sell_quantity,
                "signed_quantity": signed_quantity,
                "context_updates_count": len(context_rows),
                "latest_mark_px": latest_context.get("mark_px") if latest_context else None,
                "latest_open_interest": latest_context.get("open_interest") if latest_context else None,
                "latest_oracle_px": latest_context.get("oracle_px") if latest_context else None,
                "context_age_at_bucket_close_ms": context_age,
                "maximum_context_age_ms": context_age,
                "bbo_message_count": len(bbo_rows),
                "last_best_bid": latest_bbo.get("best_bid") if latest_bbo else None,
                "last_best_ask": latest_bbo.get("best_ask") if latest_bbo else None,
                "gap_count": len(gap_rows),
                "largest_gap_ms": None,
                "is_complete": not reason,
                "incompleteness_reason": reason,
                "affected_stream": "all" if gap_rows else None,
                "timestamp_confidence": timestamp_confidence,
                "context_freshness_class": "fresh" if context_age is not None and context_age <= minutes * 60_000 else "stale" if context_age is not None else "missing",
            })
        output_root.mkdir(parents=True, exist_ok=True)
        path = output_root / f"buckets_{minutes}m.jsonl"
        path.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in output), encoding="utf-8")
        results[str(minutes)] = {"bucket_count": len(output), "complete_count": sum(row["is_complete"] for row in output), "symbols": symbols}
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/research/route30_phase2b"))
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)
    print(json.dumps(build_buckets(args.input_dir, args.output_dir), indent=2))


if __name__ == "__main__":
    main()

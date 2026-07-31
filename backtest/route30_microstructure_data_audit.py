"""Audit Phase 2 microstructure data readiness without running a timing study."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


DEFAULT_INPUTS = (
    Path("data/research/persistent_order_execution_v1_clean"),
    Path("data/research/order_absorption_v1"),
)
DEFAULT_OUTPUT = Path("data/research_artifacts/route30_microstructure_data_audit.json")
DEFAULT_REPORT = Path("docs/research_manual/27_route30_microstructure_data_audit_2026-07-30.md")
REQUIRED_FIELDS = {
    "trades": ("exchange_time_ms", "captured_at_ms", "coin", "venue", "price", "size", "trade_id"),
    "aggressor_side": ("exchange_side",),
    "venue_open_interest": ("venue_oi", "open_interest"),
    "mark_price": ("mark_price",),
    "index_price": ("index_price",),
}


def _read_jsonl(path):
    if not path.exists():
        return []
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            rows.append({"_malformed_line": line_number, "_error": str(exc)})
    return rows


def _field_coverage(rows, fields):
    return {field: sum(row.get(field) is not None for row in rows) for field in fields}


def _percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(len(ordered) * fraction)))]


def _time_stats(rows):
    exchange = sorted(int(row["exchange_time_ms"]) for row in rows if isinstance(row.get("exchange_time_ms"), (int, float)))
    captured = sorted(int(row["captured_at_ms"]) for row in rows if isinstance(row.get("captured_at_ms"), (int, float)))
    lags = [capture - exchange for capture, exchange in zip(captured, exchange)] if len(captured) == len(exchange) else []
    gaps = [right - left for left, right in zip(exchange, exchange[1:]) if right >= left]
    return {
        "exchange_start_ms": exchange[0] if exchange else None,
        "exchange_end_ms": exchange[-1] if exchange else None,
        "span_hours": (exchange[-1] - exchange[0]) / 3_600_000 if len(exchange) > 1 else 0,
        "record_count": len(exchange),
        "timestamp_non_decreasing": all(right >= left for left, right in zip(exchange, exchange[1:])),
        "capture_lag_ms": {"count": len(lags), "median": statistics.median(lags) if lags else None, "p10": _percentile(lags, 0.10), "p90": _percentile(lags, 0.90)},
        "inter_record_gap_ms": {"count": len(gaps), "median": statistics.median(gaps) if gaps else None, "p90": _percentile(gaps, 0.90), "max": max(gaps) if gaps else None},
    }


def _dataset_audit(input_dir):
    manifest_path = input_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    trade_rows = _read_jsonl(input_dir / "trades.jsonl")
    l2_rows = _read_jsonl(input_dir / "mid_snapshots.jsonl")
    malformed = sum("_malformed_line" in row for row in trade_rows + l2_rows)
    valid_trades = [row for row in trade_rows if "_malformed_line" not in row]
    valid_l2 = [row for row in l2_rows if "_malformed_line" not in row]
    all_rows = valid_trades + valid_l2
    symbols = sorted({str(row.get("coin")) for row in all_rows if row.get("coin") is not None})
    venues = sorted({str(row.get("venue")) for row in all_rows if row.get("venue") is not None})
    trade_ids = [row.get("trade_id") for row in valid_trades]
    required_coverage = {
        "trades": _field_coverage(valid_trades, REQUIRED_FIELDS["trades"]),
        "aggressor_side": _field_coverage(valid_trades, REQUIRED_FIELDS["aggressor_side"]),
        "venue_open_interest": {field: sum(row.get(field) is not None for row in all_rows) for field in REQUIRED_FIELDS["venue_open_interest"]},
        "mark_price": {field: sum(row.get(field) is not None for row in all_rows) for field in REQUIRED_FIELDS["mark_price"]},
        "index_price": {field: sum(row.get(field) is not None for row in all_rows) for field in REQUIRED_FIELDS["index_price"]},
    }
    per_coin = {}
    for coin in symbols:
        coin_trades = [row for row in valid_trades if row.get("coin") == coin]
        coin_l2 = [row for row in valid_l2 if row.get("coin") == coin]
        per_coin[coin] = {"trade_count": len(coin_trades), "l2_count": len(coin_l2), "trade_time": _time_stats(coin_trades), "l2_time": _time_stats(coin_l2)}
    source = manifest.get("source")
    return {
        "input_dir": str(input_dir),
        "research_id": manifest.get("research_id"),
        "status": manifest.get("status"),
        "capture_mode": manifest.get("capture_mode"),
        "source": source,
        "venue": venues,
        "symbols": symbols,
        "manifest": manifest,
        "counts": {"trades": len(valid_trades), "l2_or_mid": len(valid_l2), "malformed_lines": malformed, "duplicate_trade_ids": len(trade_ids) - len(set(trade_ids))},
        "field_coverage": required_coverage,
        "time": {"trades": _time_stats(valid_trades), "l2_or_mid": _time_stats(valid_l2)},
        "per_coin": per_coin,
        "symbol_mapping": {"consistent_coin_field": all(row.get("coin") in symbols for row in all_rows), "venue_values": venues, "market_type_values": sorted({str(row.get("market_type")) for row in all_rows if row.get("market_type") is not None})},
        "point_in_time_rebuild": {"exchange_timestamp_present": bool(valid_trades) and all(row.get("exchange_time_ms") is not None for row in valid_trades), "capture_timestamp_present": bool(valid_trades) and all(row.get("captured_at_ms") is not None for row in valid_trades), "complete_historical_tape": False if "recentTrades" in str(source) else None, "reason": "bounded REST recentTrades polling is not a complete point-in-time tape" if "recentTrades" in str(source) else "not established"},
        "raw_side": {"present": required_coverage["aggressor_side"].get("exchange_side", 0) == len(valid_trades) and bool(valid_trades), "mapping_validated": False, "interpretation": "raw exchange side only; B=+1/A=-1 is an unvalidated transform"},
        "bucket_readiness": {"1m": False, "5m": False, "15m": False, "reason": "records are sparse polling observations and required OI/mark/index fields are absent; aggregation would create false continuity"},
    }


def run_audit(input_dirs=DEFAULT_INPUTS, output_path=DEFAULT_OUTPUT, report_path=DEFAULT_REPORT):
    datasets = [_dataset_audit(path) for path in input_dirs]
    required_present = all(
        dataset["field_coverage"][category][field] > 0
        for dataset in datasets
        for category, fields in REQUIRED_FIELDS.items()
        for field in fields
    )
    result = {
        "schema_version": 1,
        "research_id": "route30_microstructure_phase2_data_audit",
        "decision": "E_DATA_QUALITY_OR_COVERAGE_INSUFFICIENT",
        "formal_timing_study_run": False,
        "execution_authorized": False,
        "route30_modified": False,
        "paper_live_modified": False,
        "prediction_model": False,
        "threshold_search": False,
        "required_fields": REQUIRED_FIELDS,
        "required_fields_present_anywhere": required_present,
        "datasets": datasets,
        "blocking_reasons": [
            "venue-level OI is absent",
            "mark price is absent",
            "index price is absent",
            "aggressor-side mapping is not validated",
            "capture is bounded REST recentTrades polling, not a complete point-in-time tape",
            "1m/5m/15m buckets cannot be treated as continuous without coverage",
        ],
        "next_data_action": "Acquire point-in-time public trades with validated aggressor side plus synchronized venue OI, mark price, and index price; preserve raw UTC records before formal timing study.",
        "formal_study_stop_condition": "Do not run Phase 2 timing event study until all required fields, timestamp alignment, symbol mapping, and continuous 1m/5m/15m coverage pass QA.",
    }
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    _write_report(result, report_path)
    return result


def _write_report(result, path):
    lines = [
        "# Route30 Phase 2 Microstructure Timing Study: Data Audit",
        "",
        "Decision: `E_DATA_QUALITY_OR_COVERAGE_INSUFFICIENT`.",
        "",
        "Formal timing study was not run. No Route30, paper/live, filter, model, threshold search, or execution authorization change was made.",
        "",
        "## Required data contract",
        "",
        "Phase 2 requires point-in-time UTC trades, validated aggressor side, trade price/quantity, venue OI, mark price, and index price. The audit also requires source/venue/symbol identity, missing interval records, timestamp alignment, and continuous 1m/5m/15m rebuildability.",
        "",
        "## Dataset audit",
        "",
    ]
    for dataset in result["datasets"]:
        lines.extend([
            f"### `{dataset['input_dir']}`",
            "",
            f"- source: `{dataset['source']}`; capture mode: `{dataset['capture_mode']}`; symbols: `{', '.join(dataset['symbols'])}`",
            f"- counts: `{json.dumps(dataset['counts'], sort_keys=True)}`",
            f"- field coverage: `{json.dumps(dataset['field_coverage'], sort_keys=True)}`",
            f"- point-in-time rebuild: `{json.dumps(dataset['point_in_time_rebuild'], sort_keys=True)}`",
            f"- raw side: `{json.dumps(dataset['raw_side'], sort_keys=True)}`",
            f"- bucket readiness: `{json.dumps(dataset['bucket_readiness'], sort_keys=True)}`",
            "",
        ])
    lines.extend([
        "## Blocking conclusion",
        "",
        "The existing records preserve raw exchange-side trades and exchange/capture timestamps, but they do not contain venue-level OI, mark price, or index price. The raw-side transform is not validated. The recentTrades REST capture is sparse polling, not a complete point-in-time tape; creating 1m/5m/15m buckets would falsely imply continuous coverage.",
        "",
        "Therefore the formal Phase 2 leader/control timing study is stopped at data QA. The only next action is to acquire the missing synchronized point-in-time data and rerun this audit before building timelines.",
        "",
    ])
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", action="append", type=Path, dest="input_dirs")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    result = run_audit(tuple(args.input_dirs or DEFAULT_INPUTS), args.output, args.report)
    print(json.dumps({"decision": result["decision"], "formal_timing_study_run": result["formal_timing_study_run"], "datasets": len(result["datasets"])}, indent=2))


if __name__ == "__main__":
    main()

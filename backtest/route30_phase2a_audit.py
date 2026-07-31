"""Phase 2A raw-capture coverage, gap, and timestamp audit.

This audit never creates timing events or derived signal features. It only
decides whether the raw capture is ready for a later bucket rebuild.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

try:
    from backtest.route30_phase2a_capture import DEFAULT_COINS, DEFAULT_OUTPUT, RESEARCH_ID, SCHEMA_VERSION
except ModuleNotFoundError:
    from route30_phase2a_capture import DEFAULT_COINS, DEFAULT_OUTPUT, RESEARCH_ID, SCHEMA_VERSION


DEFAULT_AUDIT = Path("data/research_artifacts/route30_phase2a_coverage_audit.json")
DEFAULT_REPORT = Path("docs/research_manual/30_route30_phase2a_coverage_audit_2026-07-30.md")
EXPECTED_DURATION_MS = 7 * 24 * 3600 * 1000


def _read(path):
    if not path.exists():
        return [], 0
    rows = []
    malformed = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(value, dict):
            rows.append(value)
        else:
            malformed += 1
    return rows, malformed


def _coverage(rows):
    exchanges = [int(row["exchange_timestamp_ms"]) for row in rows if row.get("exchange_timestamp_ms") is not None]
    captures = [int(row["local_capture_timestamp_ms"]) for row in rows if row.get("local_capture_timestamp_ms") is not None]
    lags = [capture - exchange for capture, exchange in zip(captures, exchanges)] if len(captures) == len(exchanges) else []
    return {
        "records": len(rows),
        "exchange_timestamp_records": len(exchanges),
        "capture_timestamp_records": len(captures),
        "exchange_start_ms": min(exchanges) if exchanges else None,
        "exchange_end_ms": max(exchanges) if exchanges else None,
        "capture_start_ms": min(captures) if captures else None,
        "capture_end_ms": max(captures) if captures else None,
        "capture_lag_ms": {"count": len(lags), "median": statistics.median(lags) if lags else None, "max": max(lags) if lags else None},
    }


def _audit(input_dir):
    input_dir = Path(input_dir)
    manifest_path = input_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    trades, trade_malformed = _read(input_dir / "trades.jsonl")
    contexts, context_malformed = _read(input_dir / "asset_context.jsonl")
    bbo, bbo_malformed = _read(input_dir / "bbo.jsonl")
    events, event_malformed = _read(input_dir / "collector_events.jsonl")
    all_rows = trades + contexts + bbo
    symbols = sorted({row.get("symbol") for row in all_rows if row.get("symbol")})
    duplicate_keys = [(row.get("symbol"), row.get("exchange_timestamp_ms"), row.get("exchange_trade_id")) for row in trades]
    duplicate_count = len(duplicate_keys) - len(set(duplicate_keys))
    out_of_order = []
    by_symbol = defaultdict(list)
    for row in trades:
        by_symbol[row.get("symbol")].append(row)
    for symbol, rows in by_symbol.items():
        previous = None
        for row in rows:
            current = row.get("exchange_timestamp_ms")
            if previous is not None and current is not None and current < previous:
                out_of_order.append({"symbol": symbol, "previous": previous, "current": current})
            if current is not None:
                previous = max(previous or current, current)
    gaps = [row for row in events if row.get("event_type") in ("disconnect", "gap_open")]
    per_symbol = {}
    for symbol in DEFAULT_COINS:
        per_symbol[symbol] = {
            "trade": _coverage([row for row in trades if row.get("symbol") == symbol]),
            "asset_context": _coverage([row for row in contexts if row.get("symbol") == symbol]),
            "bbo": _coverage([row for row in bbo if row.get("symbol") == symbol]),
        }
    required = {
        "trades": bool(trades) and all(row.get(field) is not None for row in trades for field in ("venue", "symbol", "exchange_trade_id", "exchange_timestamp_ms", "local_capture_timestamp_ms", "price", "quantity", "raw_side", "websocket_session_id")),
        "aggressor_side_mapping": bool(manifest.get("aggressor_side_runtime_validated")) and bool(trades) and all(row.get("raw_side") in ("A", "B") for row in trades),
        "venue_oi": bool(contexts) and all(row.get("open_interest") is not None for row in contexts),
        "mark_price": bool(contexts) and all(row.get("mark_px") is not None for row in contexts),
        "index_price": bool(contexts) and all(row.get("oracle_px") is not None for row in contexts),
        "symbols": set(symbols) == set(DEFAULT_COINS),
        "raw_rebuild_inputs": bool(trades and contexts),
        "seven_day_capture": False,
        "no_malformed": trade_malformed + context_malformed + bbo_malformed + event_malformed == 0,
        "duplicates": duplicate_count == 0,
        "out_of_order": len(out_of_order) == 0,
    }
    if trades:
        captures = [row["local_capture_timestamp_ms"] for row in trades if row.get("local_capture_timestamp_ms") is not None]
        required["seven_day_capture"] = bool(captures) and max(captures) - min(captures) >= EXPECTED_DURATION_MS
    formal = all(required.values()) and not gaps
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "input_dir": str(input_dir),
        "decision": "A_DATA_READY_FORMAL_STUDY_ALLOWED" if formal else "E_COLLECTION_OR_SAMPLE_INSUFFICIENT",
        "formal_timing_study_run": False,
        "execution_authorized": False,
        "paper_live_modified": False,
        "route30_modified": False,
        "required_checks": required,
        "counts": {"trades": len(trades), "asset_context": len(contexts), "bbo": len(bbo), "collector_events": len(events), "malformed": trade_malformed + context_malformed + bbo_malformed + event_malformed, "duplicate_trade_keys": duplicate_count, "out_of_order_trades": len(out_of_order), "disconnect_or_gap_events": len(gaps)},
        "coverage": {"trades": _coverage(trades), "asset_context": _coverage(contexts), "bbo": _coverage(bbo)},
        "symbol_coverage": per_symbol,
        "gap_report": {"events": gaps, "missing_is_not_zero": True},
        "timestamp_alignment_report": {"trades": _coverage(trades), "asset_context": _coverage(contexts), "bbo": _coverage(bbo), "exchange_timestamp_required_for_context": True},
        "duplicate_out_of_order_report": {"duplicate_trade_keys": duplicate_count, "out_of_order_trades": out_of_order},
        "blocking_reasons": [name for name, passed in required.items() if not passed] + (["disconnect_or_gap_events"] if gaps else []),
    }


def run_audit(input_dir=DEFAULT_OUTPUT, output_path=DEFAULT_AUDIT, report_path=DEFAULT_REPORT):
    result = _audit(input_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    root = Path(input_dir)
    root.mkdir(parents=True, exist_ok=True)
    for name, value in (("coverage_audit.json", result), ("gap_report.json", result["gap_report"]), ("timestamp_alignment_report.json", result["timestamp_alignment_report"]), ("duplicate_out_of_order_report.json", result["duplicate_out_of_order_report"]), ("symbol_coverage.json", result["symbol_coverage"])):
        (root / name).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    _write_report(result, report_path)
    return result


def _write_report(result, path):
    lines = [
        "# Route30 Phase 2A Coverage Audit",
        "",
        f"Decision: `{result['decision']}`.",
        "",
        "`formal_timing_study_run=false`; this audit does not create timing events, transitions, factors, thresholds, or strategy logic.",
        "",
        "## Required checks",
        "",
        json.dumps(result["required_checks"], indent=2),
        "",
        "## Counts",
        "",
        json.dumps(result["counts"], indent=2),
        "",
        "## Symbol coverage",
        "",
        json.dumps(result["symbol_coverage"], indent=2),
        "",
        "## Gap report",
        "",
        json.dumps(result["gap_report"], indent=2),
        "",
        "## Timestamp alignment",
        "",
        json.dumps(result["timestamp_alignment_report"], indent=2),
        "",
        "## Duplicate and out-of-order report",
        "",
        json.dumps(result["duplicate_out_of_order_report"], indent=2),
        "",
        "## Blocking reasons",
        "",
        "- " + "\n- ".join(result["blocking_reasons"]) if result["blocking_reasons"] else "None",
        "",
        "No formal Phase 2 Timing Study may run until all required checks pass after at least seven continuous days of auditable raw capture.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_AUDIT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    result = run_audit(args.input_dir, args.output, args.report)
    print(json.dumps({"decision": result["decision"], "formal_timing_study_run": result["formal_timing_study_run"], "blocking_reasons": result["blocking_reasons"]}, indent=2))


if __name__ == "__main__":
    main()

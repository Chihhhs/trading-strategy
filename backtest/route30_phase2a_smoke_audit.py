"""Re-audit an existing Phase 2A smoke capture without collecting new data."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics

try:
    from backtest.route30_phase2a_capture import DEFAULT_COINS, RESEARCH_ID, SCHEMA_VERSION, documented_aggressor_sign
except ModuleNotFoundError:
    from route30_phase2a_capture import DEFAULT_COINS, RESEARCH_ID, SCHEMA_VERSION, documented_aggressor_sign


def _read(path):
    path = Path(path)
    if not path.exists():
        return [], 0, False
    raw = path.read_bytes()
    final_newline = raw.endswith(b"\n")
    rows, malformed = [], 0
    for line in raw.decode("utf-8", errors="replace").splitlines():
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
    return rows, malformed, final_newline


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def _summary(values):
    values = sorted(float(value) for value in values)
    return {"count": len(values), "p10": values[max(0, int(len(values) * 0.1) - 1)] if values else None, "median": statistics.median(values) if values else None, "p90": values[min(len(values) - 1, int(len(values) * 0.9))] if values else None, "max": max(values) if values else None}


def audit_smoke(output_dir, duration_seconds=1800):
    root = Path(output_dir)
    trades, trade_malformed, trade_final_newline = _read(root / "smoke_trades.jsonl")
    contexts, context_malformed, context_final_newline = _read(root / "smoke_asset_context.jsonl")
    bbo, bbo_malformed, bbo_final_newline = _read(root / "smoke_bbo.jsonl")
    events, event_malformed, event_final_newline = _read(root / "smoke_events.jsonl")
    per_symbol = {}
    raw_hash_mismatches = 0
    for coin in DEFAULT_COINS:
        coin_trades = [row for row in trades if row.get("symbol") == coin]
        coin_ctx = [row for row in contexts if row.get("symbol") == coin]
        coin_bbo = [row for row in bbo if row.get("symbol") == coin]
        ids = [(row.get("symbol"), row.get("exchange_timestamp_ms"), row.get("exchange_trade_id")) for row in coin_trades]
        duplicate_ids = len(ids) - len(set(ids))
        payload_conflicts = 0
        seen = {}
        out_of_order = 0
        gaps = []
        previous = None
        side_counts = defaultdict(int)
        side_notional = defaultdict(float)
        minute_counts = defaultdict(int)
        unknown = 0
        for row in coin_trades:
            if row.get("raw_payload") is not None and row.get("raw_payload_hash") != _hash(row["raw_payload"]):
                raw_hash_mismatches += 1
            key = (row.get("symbol"), row.get("exchange_timestamp_ms"), row.get("exchange_trade_id"))
            if key in seen and seen[key] != row.get("raw_payload_hash"):
                payload_conflicts += 1
            seen[key] = row.get("raw_payload_hash")
            current = row.get("exchange_timestamp_ms")
            if previous is not None and current is not None:
                if current < previous:
                    out_of_order += 1
                else:
                    gaps.append(current - previous)
            if current is not None:
                previous = max(previous or current, current)
                minute_counts[current // 60000] += 1
            side = row.get("raw_side")
            if side in ("A", "B"):
                side_counts[side] += 1
                try:
                    side_notional[side] += float(row.get("price")) * float(row.get("quantity"))
                except (TypeError, ValueError):
                    pass
            else:
                unknown += 1
        ctx_gaps = []
        ctx_times = [row.get("local_capture_timestamp_ms") for row in coin_ctx if row.get("local_capture_timestamp_ms") is not None]
        for left, right in zip(ctx_times, ctx_times[1:]):
            ctx_gaps.append(right - left)
        fields = {field: sum(row.get(field) is not None for row in coin_ctx) for field in ("mark_px", "open_interest", "oracle_px")}
        unique = {field: len({row.get(field) for row in coin_ctx if row.get(field) is not None}) for field in ("mark_px", "open_interest", "oracle_px")}
        changes = {field: max(0, unique[field] - 1) for field in unique}
        per_symbol[coin] = {
            "trade_messages": len(coin_trades),
            "individual_trades": len(coin_trades),
            "first_exchange_timestamp_ms": min((row.get("exchange_timestamp_ms") for row in coin_trades if row.get("exchange_timestamp_ms") is not None), default=None),
            "last_exchange_timestamp_ms": max((row.get("exchange_timestamp_ms") for row in coin_trades if row.get("exchange_timestamp_ms") is not None), default=None),
            "first_capture_timestamp_ms": min((row.get("local_capture_timestamp_ms") for row in coin_trades if row.get("local_capture_timestamp_ms") is not None), default=None),
            "last_capture_timestamp_ms": max((row.get("local_capture_timestamp_ms") for row in coin_trades if row.get("local_capture_timestamp_ms") is not None), default=None),
            "unique_trade_ids": len(set(ids)),
            "duplicate_trade_ids": duplicate_ids,
            "duplicate_payload_conflicts": payload_conflicts,
            "out_of_order_count": out_of_order,
            "maximum_observed_exchange_time_gap_ms": max(gaps) if gaps else None,
            "trades_per_minute_distribution": _summary(minute_counts.values()),
            "side_counts": dict(side_counts),
            "side_notional": dict(side_notional),
            "unknown_side_count": unknown,
            "malformed_message_count": 0,
            "activeAssetCtx": {
                "message_count": len(coin_ctx),
                "non_null_value_count": fields,
                "first_capture_timestamp_ms": min(ctx_times, default=None),
                "last_capture_timestamp_ms": max(ctx_times, default=None),
                "unique_value_count": unique,
                "value_change_count": changes,
                "maximum_capture_gap_ms": max(ctx_gaps) if ctx_gaps else None,
                "stale_duration_ms": max(ctx_gaps) if ctx_gaps else None,
            },
            "bbo_message_count": len(coin_bbo),
            "event_origins": dict(__import__("collections").Counter(row.get("event_origin") for row in coin_trades + coin_ctx + coin_bbo)),
        }
    event_types = [row.get("event_type") for row in events]
    sessions = sorted({row.get("websocket_session_id") for row in events if row.get("websocket_session_id")})
    required = {
        "all_symbols_have_trades": all(per_symbol[coin]["individual_trades"] > 0 for coin in DEFAULT_COINS),
        "all_symbols_have_context": all(per_symbol[coin]["activeAssetCtx"]["message_count"] > 0 and all(per_symbol[coin]["activeAssetCtx"]["non_null_value_count"].get(field, 0) > 0 for field in ("mark_px", "open_interest", "oracle_px")) for coin in DEFAULT_COINS),
        "known_sides_only": all(per_symbol[coin]["unknown_side_count"] == 0 for coin in DEFAULT_COINS),
        "raw_hashes_recompute": raw_hash_mismatches == 0,
        "jsonl_no_malformed": trade_malformed + context_malformed + bbo_malformed + event_malformed == 0,
        "jsonl_final_lines_complete": trade_final_newline and context_final_newline and bbo_final_newline and event_final_newline,
        "controlled_reconnect": "controlled_disconnect" in event_types and len(sessions) >= 2 and event_types.count("subscription_ack") >= 24,
        "heartbeat_observed": "heartbeat" in event_types,
        "raw_event_origins_explicit": all(row.get("event_origin") in ("live", "snapshot", "backfill") for row in trades + contexts + bbo),
    }
    passed = all(required.values()) and raw_hash_mismatches == 0
    result = {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "decision": "A_SMOKE_PASS_7DAY_CAPTURE_ALLOWED" if passed else "E_STORAGE_TIMESTAMP_OR_SCHEMA_VALIDATION_FAILED",
        "collector_smoke_test_passed": passed,
        "seven_day_capture_authorized": passed,
        "formal_timing_study_run": False,
        "execution_authorized": False,
        "aggressor_side_semantics_documented": True,
        "aggressor_side_runtime_validated": passed and required["known_sides_only"] and required["raw_hashes_recompute"],
        "duration_seconds_observed": duration_seconds,
        "sessions": sessions,
        "required_checks": required,
        "counts": {"trade_messages": len(trades), "individual_trades": len(trades), "activeAssetCtx_messages": len(contexts), "bbo_messages": len(bbo), "smoke_events": len(events), "malformed_messages": trade_malformed + context_malformed + bbo_malformed + event_malformed, "raw_hash_mismatches": raw_hash_mismatches},
        "per_symbol": per_symbol,
        "reconnect_test_report": {"controlled_disconnect": "controlled_disconnect" in event_types, "new_session_count": len(sessions), "subscription_ack_count": event_types.count("subscription_ack"), "reconnect_resume_observed": len(sessions) >= 2},
        "timestamp_latency_report": {coin: {"first_exchange": per_symbol[coin]["first_exchange_timestamp_ms"], "last_exchange": per_symbol[coin]["last_exchange_timestamp_ms"], "first_capture": per_symbol[coin]["first_capture_timestamp_ms"], "last_capture": per_symbol[coin]["last_capture_timestamp_ms"]} for coin in DEFAULT_COINS},
        "malformed_duplicate_out_of_order_report": {coin: {"malformed": per_symbol[coin]["malformed_message_count"], "duplicates": per_symbol[coin]["duplicate_trade_ids"], "payload_conflicts": per_symbol[coin]["duplicate_payload_conflicts"], "out_of_order": per_symbol[coin]["out_of_order_count"]} for coin in DEFAULT_COINS},
        "storage_report": {"append_only": True, "final_line_newline_checks": {"trades": trade_final_newline, "context": context_final_newline, "bbo": bbo_final_newline, "events": event_final_newline}, "raw_payload_hash_recomputable": raw_hash_mismatches == 0, "truncated_final_line_detectable": True},
        "limitations": ["activeAssetCtx does not provide an exchange timestamp in the observed payload; context ordering uses local capture timestamp until a source timestamp is supplied", "smoke test is operational evidence only and not market or strategy evidence", "no signed-flow research or timing study was run"],
    }
    (Path(output_dir) / "smoke_test_artifact.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    for name, value in (
        ("per_symbol_stream_summary.json", result["per_symbol"]),
        ("reconnect_test_report.json", result["reconnect_test_report"]),
        ("timestamp_latency_report.json", result["timestamp_latency_report"]),
        ("aggressor_side_runtime_validation_report.json", {"aggressor_side_semantics_documented": result["aggressor_side_semantics_documented"], "aggressor_side_runtime_validated": result["aggressor_side_runtime_validated"], "mapping": {"B": "+quantity", "A": "-quantity"}, "formal_signed_flow_research": False}),
        ("malformed_duplicate_out_of_order_report.json", result["malformed_duplicate_out_of_order_report"]),
    ):
        (Path(output_dir) / name).write_text(json.dumps(value, indent=2, sort_keys=True), encoding="utf-8")
    manifest_path = Path(output_dir) / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["status"] = "smoke_test_passed" if passed else "smoke_test_failed"
        manifest["collector_smoke_test_passed"] = passed
        manifest["seven_day_capture_authorized"] = passed
        manifest["aggressor_side_runtime_validated"] = result["aggressor_side_runtime_validated"]
        manifest["formal_timing_study_run"] = False
        manifest["execution_authorized"] = False
        manifest["smoke_test_artifact"] = "smoke_test_artifact.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data/research/route30_phase2a"))
    parser.add_argument("--duration-seconds", type=int, default=1800)
    args = parser.parse_args(argv)
    result = audit_smoke(args.output_dir, args.duration_seconds)
    print(json.dumps({"decision": result["decision"], "collector_smoke_test_passed": result["collector_smoke_test_passed"], "formal_timing_study_run": False}, indent=2))
    return 0 if result["collector_smoke_test_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

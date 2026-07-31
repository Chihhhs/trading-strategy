"""Operational-only health check for the Phase 2B capture.

This module deliberately does not read rank data or derive any market signal.
It reports collector, stream, storage, and raw-file integrity state only.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import time


STREAM_FILES = {
    "trades": "trades.jsonl",
    "activeAssetCtx": "asset_context.jsonl",
    "bbo": "bbo.jsonl",
}
REQUIRED_STREAMS = ("trades", "activeAssetCtx")
STALE_SECONDS = {"trades": 180, "activeAssetCtx": 180, "bbo": 300}


def _now_ms():
    return int(time.time() * 1000)


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def _hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _read_jsonl(path):
    rows, errors, truncated = [], [], False
    if not path.exists():
        return rows, errors, truncated
    raw = path.read_bytes()
    truncated = bool(raw) and not raw.endswith(b"\n")
    for number, line in enumerate(raw.splitlines(), 1):
        try:
            rows.append(json.loads(line))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append({"line": number, "error": type(exc).__name__})
    return rows, errors, truncated


def _file_info(path, previous):
    exists = path.exists()
    stat = path.stat() if exists else None
    old = previous.get(path.name, {}) if isinstance(previous, dict) else {}
    old_size = old.get("size_bytes")
    return {
        "exists": exists,
        "size_bytes": stat.st_size if stat else 0,
        "modified_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat else None,
        "size_delta_bytes": (stat.st_size - old_size) if stat and old_size is not None else None,
        "growth_observable": bool(old) and bool(stat) and old_size is not None and stat.st_size > old_size,
    }


def _stream_rows(root, stream):
    rows, errors, truncated = _read_jsonl(root / STREAM_FILES[stream])
    return rows, errors, truncated


def _stream_summary(root, stream, symbols, now_ms, previous_files):
    rows, errors, truncated = _stream_rows(root, stream)
    per_symbol = {}
    duplicate_keys, payloads = set(), {}
    duplicate_count = conflict_count = out_of_order = unknown_side = 0
    last_exchange = {}
    for row in rows:
        symbol = row.get("symbol")
        if symbol not in symbols:
            continue
        captured = row.get("local_capture_timestamp_ms")
        exchange = row.get("exchange_timestamp_ms")
        item = per_symbol.setdefault(symbol, {"event_count": 0, "last_capture_timestamp_ms": None, "last_exchange_timestamp_ms": None, "first_capture_timestamp_ms": None})
        item["event_count"] += 1
        item["last_capture_timestamp_ms"] = max(item["last_capture_timestamp_ms"] or 0, captured or 0)
        item["first_capture_timestamp_ms"] = min(item["first_capture_timestamp_ms"] or captured or 0, captured or 0)
        item["last_exchange_timestamp_ms"] = max(item["last_exchange_timestamp_ms"] or 0, exchange or 0)
        if stream == "trades":
            side = str(row.get("raw_side") or "").upper()
            if side not in {"A", "B"}:
                unknown_side += 1
            key = (symbol, exchange, row.get("exchange_trade_id"))
            if key in duplicate_keys:
                duplicate_count += 1
                if payloads.get(key) != row.get("raw_payload_hash"):
                    conflict_count += 1
            duplicate_keys.add(key)
            payloads[key] = row.get("raw_payload_hash")
            if exchange is not None and exchange < last_exchange.get(symbol, exchange):
                out_of_order += 1
            last_exchange[symbol] = max(last_exchange.get(symbol, exchange), exchange)
    for symbol in symbols:
        item = per_symbol.setdefault(symbol, {"event_count": 0, "last_capture_timestamp_ms": None, "last_exchange_timestamp_ms": None, "first_capture_timestamp_ms": None})
        age = (now_ms - item["last_capture_timestamp_ms"]) / 1000 if item["last_capture_timestamp_ms"] else None
        item["stale_duration_seconds"] = age
        item["receiving"] = age is not None and age <= STALE_SECONDS[stream]
    return {
        "stream": stream,
        "file": STREAM_FILES[stream],
        "file_info": _file_info(root / STREAM_FILES[stream], previous_files),
        "event_count": len(rows),
        "malformed_message_count": len(errors),
        "truncated_final_line": truncated,
        "duplicate_trade_count": duplicate_count if stream == "trades" else 0,
        "duplicate_payload_conflict_count": conflict_count if stream == "trades" else 0,
        "out_of_order_count": out_of_order if stream == "trades" else 0,
        "unknown_side_count": unknown_side if stream == "trades" else 0,
        "symbols": per_symbol,
    }


def _event_summary(root, symbols, now_ms):
    rows, errors, truncated = _read_jsonl(root / "collector_events.jsonl")
    types = {}
    sessions = set()
    last_heartbeat = None
    for row in rows:
        types[row.get("event_type")] = types.get(row.get("event_type"), 0) + 1
        if row.get("session_id"):
            sessions.add(row["session_id"])
        if row.get("event_type") == "heartbeat":
            last_heartbeat = max(last_heartbeat or 0, row.get("event_timestamp_ms") or 0)
    return {
        "event_count": len(rows), "malformed_count": len(errors), "truncated_final_line": truncated,
        "event_type_counts": types, "session_ids": sorted(sessions),
        "last_heartbeat_ms": last_heartbeat,
        "heartbeat_age_seconds": (now_ms - last_heartbeat) / 1000 if last_heartbeat else None,
    }


def audit(root, *, now_ms=None, previous=None):
    root = Path(root)
    now_ms = now_ms or _now_ms()
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    symbols = sorted(str(x).upper() for x in manifest.get("symbols", []))
    previous_files = (previous or {}).get("files", {}) if isinstance(previous, dict) else {}
    streams = {name: _stream_summary(root, name, symbols, now_ms, previous_files) for name in STREAM_FILES}
    events = _event_summary(root, symbols, now_ms)
    file_names = set(STREAM_FILES.values()) | {"collector_events.jsonl"}
    all_files = {name: _file_info(root / name, previous_files) for name in file_names}
    storage = shutil.disk_usage(root)
    corruption = sum(x["malformed_message_count"] for x in streams.values()) + events["malformed_count"]
    conflicts = sum(x["duplicate_payload_conflict_count"] for x in streams.values())
    required_receiving = all(streams[name]["symbols"][symbol]["receiving"] for name in REQUIRED_STREAMS for symbol in symbols)
    bbo_receiving = all(streams["bbo"]["symbols"][symbol]["receiving"] for symbol in symbols)
    stale_required = not required_receiving
    reasons = []
    if corruption or conflicts:
        reasons.append("raw_json_or_payload_corruption")
    if stale_required:
        reasons.append("required_stream_stale_or_not_receiving")
    if not (root / "manifest.json").exists() or manifest.get("collector_version") != "phase2a-ws-v1.1":
        reasons.append("collector_version_or_manifest_invalid")
    if storage.free < 1_000_000_000:
        reasons.append("low_disk_space")
    if not events["event_type_counts"].get("subscription_ack"):
        reasons.append("subscription_ack_not_recorded")
    if reasons and (corruption or conflicts or stale_required):
        classification = "FAILED"
    elif reasons or not bbo_receiving or not events["event_type_counts"].get("subscription_ack"):
        classification = "DEGRADED"
    else:
        classification = "HEALTHY"
    return {
        "artifact_type": "route30_phase2b_operational_health",
        "generated_utc": _iso(now_ms), "classification": classification, "reasons": reasons,
        "research_frozen": True, "research_statistics_generated": False,
        "formal_timing_study_run": False, "execution_authorized": False,
        "process_alive": "unknown_without_pid",
        "process_alive_inferred": events["heartbeat_age_seconds"] is not None and events["heartbeat_age_seconds"] <= 120,
        "websocket_alive": events["heartbeat_age_seconds"] is not None and events["heartbeat_age_seconds"] <= 120,
        "subscription_active": bool(events["event_type_counts"].get("subscription_ack")),
        "subscription_active_inferred": bool(events["event_type_counts"].get("connect")) and bool(streams["trades"]["event_count"]),
        "stream_receiving": {name: all(v["receiving"] for v in data["symbols"].values()) for name, data in streams.items()},
        "symbol_receiving": {name: {symbol: data["symbols"][symbol]["receiving"] for symbol in symbols} for name, data in streams.items()},
        "storage": {"root": str(root.resolve()), "free_bytes": storage.free, "total_bytes": storage.total, "files": all_files},
        "collector_events": events, "streams": streams,
        "capture_manifest_status": manifest.get("status"), "planned_duration_seconds": manifest.get("planned_duration_seconds"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="data/research/route30_phase2b")
    parser.add_argument("--output", default="data/research_artifacts/route30_phase2b_health_latest.json")
    args = parser.parse_args()
    result = audit(Path(args.root))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"classification": result["classification"], "reasons": result["reasons"], "output": args.output}, indent=2))


if __name__ == "__main__":
    main()

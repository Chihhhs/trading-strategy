"""Research-only raw records for persistent order execution v1."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


RESEARCH_ID = "persistent_order_execution_v1"
SCHEMA_VERSION = 1


def _stable_key(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_recent_trades(payload: Iterable[dict[str, Any]], coin: str, *, captured_at_ms: int) -> list[dict[str, Any]]:
    rows = []
    for item in payload or []:
        if not isinstance(item, dict):
            continue
        trade_coin = str(item.get("coin") or coin).upper()
        if trade_coin != str(coin).upper():
            continue
        trade_id = str(item.get("tid")) if item.get("tid") is not None else _stable_key(item)
        rows.append({
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "record_type": "trade",
            "source": "hyperliquid_info_recentTrades",
            "venue": "hyperliquid",
            "market_type": "perpetual",
            "coin": trade_coin,
            "trade_id": trade_id,
            "exchange_time_ms": _as_int(item.get("time")),
            "captured_at_ms": int(captured_at_ms),
            "exchange_side": None if item.get("side") is None else str(item.get("side")),
            "price": None if item.get("px") is None else str(item.get("px")),
            "size": None if item.get("sz") is None else str(item.get("sz")),
            "transaction_hash": None if item.get("hash") is None else str(item.get("hash")),
            "raw_payload_hash": _stable_key(item),
            "raw_payload": {key: value for key, value in item.items() if key != "users"},
        })
    return rows


def normalize_l2_snapshot(payload: dict[str, Any], coin: str, *, captured_at_ms: int) -> dict[str, Any]:
    levels = payload.get("levels") if isinstance(payload, dict) else None
    levels = levels if isinstance(levels, list) else [[], []]
    bids = levels[0] if len(levels) > 0 and isinstance(levels[0], list) else []
    asks = levels[1] if len(levels) > 1 and isinstance(levels[1], list) else []
    best_bid = bids[0].get("px") if bids and isinstance(bids[0], dict) else None
    best_ask = asks[0].get("px") if asks and isinstance(asks[0], dict) else None
    try:
        mid_price = str((float(best_bid) + float(best_ask)) / 2) if best_bid is not None and best_ask is not None else None
    except (TypeError, ValueError):
        mid_price = None
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "mid_snapshot",
        "source": "hyperliquid_info_l2Book",
        "venue": "hyperliquid",
        "market_type": "perpetual",
        "coin": str(coin).upper(),
        "exchange_time_ms": _as_int(payload.get("time")) if isinstance(payload, dict) else None,
        "captured_at_ms": int(captured_at_ms),
        "best_bid": None if best_bid is None else str(best_bid),
        "best_ask": None if best_ask is None else str(best_ask),
        "mid_price": mid_price,
        "raw_payload_hash": _stable_key(payload),
        "raw_payload": payload,
    }


def append_jsonl(path: str | Path, rows: Iterable[dict[str, Any]]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")
    return len(rows)


def _read_jsonl(path: str | Path) -> tuple[list[dict[str, Any]], int]:
    target = Path(path)
    if not target.exists():
        return [], 0
    rows: list[dict[str, Any]] = []
    malformed = 0
    for line in target.read_text(encoding="utf-8").splitlines():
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


def build_qa_report(output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    manifest = {}
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}
    trades, trade_malformed = _read_jsonl(root / "trades.jsonl")
    mids, mid_malformed = _read_jsonl(root / "mid_snapshots.jsonl")
    logs, log_malformed = _read_jsonl(root / "collector_log.jsonl")
    events, event_malformed = _read_jsonl(root / "event_ledger.jsonl")
    contract_errors = sum(
        1 for row in trades + logs + events
        if row.get("research_id") != RESEARCH_ID or row.get("schema_version") != SCHEMA_VERSION
    )
    duplicate_trade_ids = len(trades) - len({row.get("trade_id") for row in trades})
    invalid_rows = 0
    for row in trades:
        try:
            if float(row.get("price")) <= 0 or float(row.get("size")) <= 0:
                invalid_rows += 1
        except (TypeError, ValueError):
            invalid_rows += 1
    checks = {
        "manifest_contract": manifest.get("research_id") == RESEARCH_ID,
        "record_contract": contract_errors == 0,
        "no_malformed_jsonl": trade_malformed + mid_malformed + log_malformed + event_malformed == 0,
        "trade_ids_unique": duplicate_trade_ids == 0,
        "trade_values_valid": invalid_rows == 0,
        "orders_disabled": all(row.get("orders_enabled") is False for row in logs),
        "collector_errors_absent": all(not row.get("error") for row in logs),
    }
    raw_pass = all(checks.values())
    qa_status = "PASS_RAW_UNDERPOWERED" if raw_pass and not events else "PASS_RAW_WITH_EVENTS" if raw_pass else "FAIL_RAW_QA"
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "raw_data_qa_report",
        "decision": "NEXT" if raw_pass else "HOLD",
        "qa_status": qa_status,
        "checks": checks,
        "counts": {
            "trades": len(trades),
            "mid_snapshots": len(mids),
            "collector_cycles": len(logs),
            "successful_cycles": sum(1 for row in logs if row.get("trades_status") == "ok"),
            "l2_successful_cycles": sum(1 for row in logs if row.get("l2_status") == "ok"),
            "collector_error_rows": sum(1 for row in logs if row.get("error")),
            "event_rows": len(events),
            "malformed_lines": trade_malformed + mid_malformed + log_malformed + event_malformed,
        },
        "coverage": {
            "expected_coins": sorted(str(coin).upper() for coin in manifest.get("coins", [])),
            "trade_coins": sorted({str(row.get("coin")) for row in trades if row.get("coin")}),
        },
        "trade_quality": {"duplicate_trade_ids": duplicate_trade_ids, "invalid_value_rows": invalid_rows},
        "limitations": [
            "The bounded REST sample is not a complete historical trade tape.",
            "CVD and event outcomes are not valid until side mapping and fixed buckets are frozen.",
            "NEXT is a data-readiness decision, not evidence of predictive alpha or promotion readiness.",
        ],
    }


def write_qa_report(output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    report = build_qa_report(root)
    (root / "qa_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    append_jsonl(root / "research_log.jsonl", [{
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "research_decision",
        "decision": report["decision"],
        "qa_status": report["qa_status"],
        "counts": report["counts"],
        "orders_enabled": False,
    }])
    return report


def build_collector_log(*, coin: str, captured_at_ms: int, status: str, trade_count: int, l2_status: str = "not_requested", l2_count: int = 0, error: str | None = None) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "collector_cycle",
        "captured_at_ms": int(captured_at_ms),
        "captured_at": datetime.fromtimestamp(int(captured_at_ms) / 1000, tz=timezone.utc).isoformat(),
        "coin": str(coin).upper(),
        "trades_status": status,
        "trade_count": int(trade_count),
        "l2_status": l2_status,
        "l2_count": int(l2_count),
        "error": error,
        "orders_enabled": False,
    }

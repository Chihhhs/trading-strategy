"""Research-only records for the order-absorption v1 data contract.

This module normalizes public market data into append-only JSONL records. It
does not classify trader identity, place orders, or change live configuration.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


RESEARCH_ID = "order_absorption_v1"
SCHEMA_VERSION = 1


def utc_iso(timestamp_ms: int | None = None) -> str:
    moment = (
        datetime.fromtimestamp(int(timestamp_ms) / 1000, tz=timezone.utc)
        if timestamp_ms is not None
        else datetime.now(timezone.utc)
    )
    return moment.isoformat()


def _as_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_text(value: Any) -> str | None:
    return None if value is None else str(value)


def _stable_key(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def normalize_l2_snapshot(payload: dict[str, Any], coin: str, *, captured_at_ms: int) -> dict[str, Any]:
    levels = payload.get("levels") if isinstance(payload, dict) else None
    levels = levels if isinstance(levels, list) else [[], []]
    bids = levels[0] if len(levels) > 0 and isinstance(levels[0], list) else []
    asks = levels[1] if len(levels) > 1 and isinstance(levels[1], list) else []
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "l2_snapshot",
        "source": "hyperliquid_info_l2Book",
        "venue": "hyperliquid",
        "market_type": "perpetual",
        "coin": str(coin).upper(),
        "exchange_time_ms": _as_int(payload.get("time")) if isinstance(payload, dict) else None,
        "captured_at_ms": int(captured_at_ms),
        "bids": bids,
        "asks": asks,
        "raw_payload_hash": _stable_key(payload),
        "raw_payload": payload,
    }


def normalize_recent_trades(payload: Iterable[dict[str, Any]], coin: str, *, captured_at_ms: int) -> list[dict[str, Any]]:
    rows = []
    for item in payload or []:
        if not isinstance(item, dict):
            continue
        trade_coin = str(item.get("coin") or coin).upper()
        if trade_coin != str(coin).upper():
            continue
        trade_id = _as_text(item.get("tid")) or _stable_key(
            {
                "coin": trade_coin,
                "side": item.get("side"),
                "px": item.get("px"),
                "sz": item.get("sz"),
                "time": item.get("time"),
            }
        )
        rows.append(
            {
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
                "exchange_side": _as_text(item.get("side")),
                "price": _as_text(item.get("px")),
                "size": _as_text(item.get("sz")),
                "transaction_hash": _as_text(item.get("hash")),
                "raw_payload_hash": _stable_key(item),
                "raw_payload": {key: value for key, value in item.items() if key != "users"},
            }
        )
    return rows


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


def read_jsonl(path: str | Path) -> tuple[list[dict[str, Any]], int]:
    """Read JSONL records and count malformed non-empty lines."""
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


def _decimal(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def build_qa_report(output_dir: str | Path) -> dict[str, Any]:
    """Build a deterministic raw-data QA report for replay and review."""
    root = Path(output_dir)
    manifest = {}
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            manifest = {}

    l2_rows, l2_malformed = read_jsonl(root / "l2_snapshots.jsonl")
    trade_rows, trade_malformed = read_jsonl(root / "trades.jsonl")
    log_rows, log_malformed = read_jsonl(root / "collector_log.jsonl")
    event_rows, event_malformed = read_jsonl(root / "event_ledger.jsonl")
    expected_schema = SCHEMA_VERSION

    def contract_errors(rows: list[dict[str, Any]]) -> int:
        return sum(
            1
            for row in rows
            if row.get("research_id") != RESEARCH_ID
            or row.get("schema_version") != expected_schema
        )

    duplicate_trade_ids = len(trade_rows) - len({row.get("trade_id") for row in trade_rows})
    invalid_book_rows = 0
    crossed_books = 0
    invalid_level_rows = 0
    lags: list[int] = []
    negative_lag_rows = 0
    for row in l2_rows:
        bids = row.get("bids") if isinstance(row.get("bids"), list) else []
        asks = row.get("asks") if isinstance(row.get("asks"), list) else []
        bid_prices = [_decimal(level.get("px")) for level in bids if isinstance(level, dict)]
        ask_prices = [_decimal(level.get("px")) for level in asks if isinstance(level, dict)]
        bid_sizes = [_decimal(level.get("sz")) for level in bids if isinstance(level, dict)]
        ask_sizes = [_decimal(level.get("sz")) for level in asks if isinstance(level, dict)]
        if (
            not bid_prices
            or not ask_prices
            or any(price is None or price <= 0 for price in bid_prices + ask_prices)
            or any(size is None or size <= 0 for size in bid_sizes + ask_sizes)
        ):
            invalid_book_rows += 1
        if bid_prices and ask_prices and max(bid_prices) >= min(ask_prices):
            crossed_books += 1
        if bid_prices != sorted(bid_prices, reverse=True) or ask_prices != sorted(ask_prices):
            invalid_level_rows += 1
        exchange_time = row.get("exchange_time_ms")
        captured_time = row.get("captured_at_ms")
        if isinstance(exchange_time, int) and isinstance(captured_time, int):
            lag = captured_time - exchange_time
            lags.append(lag)
            if lag < 0:
                negative_lag_rows += 1

    trade_coins = sorted({str(row.get("coin")) for row in trade_rows if row.get("coin")})
    l2_coins = sorted({str(row.get("coin")) for row in l2_rows if row.get("coin")})
    statuses_ok = sum(
        1 for row in log_rows if row.get("l2_status") == "ok" and row.get("trades_status") == "ok"
    )
    expected_coins = sorted(str(coin).upper() for coin in manifest.get("coins", []))
    checks = {
        "manifest_contract": manifest.get("research_id") == RESEARCH_ID,
        "record_contract": contract_errors(l2_rows + trade_rows + log_rows + event_rows) == 0,
        "no_malformed_jsonl": l2_malformed + trade_malformed + log_malformed + event_malformed == 0,
        "trade_ids_unique": duplicate_trade_ids == 0,
        "l2_books_valid": invalid_book_rows == 0 and crossed_books == 0 and invalid_level_rows == 0,
        "timestamps_non_negative": negative_lag_rows == 0,
        "orders_disabled": all(row.get("orders_enabled") is False for row in log_rows),
    }
    raw_pass = all(checks.values())
    report = {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "raw_data_qa_report",
        "decision": "NEXT" if raw_pass and not event_rows else "HOLD",
        "qa_status": "PASS_RAW_UNDERPOWERED" if raw_pass and not event_rows else "FAIL_RAW_QA",
        "checks": checks,
        "counts": {
            "l2_snapshots": len(l2_rows),
            "trades": len(trade_rows),
            "collector_cycles": len(log_rows),
            "successful_cycles": statuses_ok,
            "event_rows": len(event_rows),
            "malformed_lines": l2_malformed + trade_malformed + log_malformed + event_malformed,
        },
        "coverage": {
            "expected_coins": expected_coins,
            "l2_coins": l2_coins,
            "trade_coins": trade_coins,
            "missing_l2_coins": sorted(set(expected_coins) - set(l2_coins)),
            "missing_trade_coins": sorted(set(expected_coins) - set(trade_coins)),
        },
        "trade_quality": {"duplicate_trade_ids": duplicate_trade_ids},
        "l2_quality": {
            "invalid_book_rows": invalid_book_rows,
            "crossed_books": crossed_books,
            "invalid_level_rows": invalid_level_rows,
        },
        "timestamp_quality": {
            "rows_with_lag": len(lags),
            "min_lag_ms": min(lags) if lags else None,
            "max_lag_ms": max(lags) if lags else None,
            "negative_lag_rows": negative_lag_rows,
        },
        "limitations": [
            "The bounded REST sample is not a complete historical trade or L2 tape.",
            "No event outcomes are valid until aggressor-side mapping and fixed horizons are frozen.",
            "NEXT is a data-readiness decision, not evidence of predictive alpha or promotion readiness.",
        ],
    }
    return report


def write_qa_report(output_dir: str | Path) -> dict[str, Any]:
    root = Path(output_dir)
    report = build_qa_report(root)
    (root / "qa_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    append_jsonl(
        root / "research_log.jsonl",
        [{
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "record_type": "research_decision",
            "decision": report["decision"],
            "qa_status": report["qa_status"],
            "counts": report["counts"],
            "orders_enabled": False,
        }],
    )
    return report


def build_collector_log(*, coin: str, captured_at_ms: int, l2_status: str, trades_status: str, l2_count: int, trade_count: int, error: str | None = None) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "collector_cycle",
        "captured_at_ms": int(captured_at_ms),
        "captured_at": utc_iso(captured_at_ms),
        "coin": str(coin).upper(),
        "l2_status": l2_status,
        "trades_status": trades_status,
        "l2_count": int(l2_count),
        "trade_count": int(trade_count),
        "error": error,
        "orders_enabled": False,
    }

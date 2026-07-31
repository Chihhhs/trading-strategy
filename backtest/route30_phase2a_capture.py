"""Research-only Phase 2A Hyperliquid microstructure capture.

The collector is intentionally separate from Route30, paper, and live state.
It captures raw websocket trades and active-asset context for BTC/ETH/SOL/BNB.
It does not compute signed flow or run a timing study until side mapping and
the data audit are explicitly approved.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
import uuid


DEFAULT_COINS = ("BNB", "BTC", "ETH", "SOL")
DEFAULT_WS_URL = "wss://api.hyperliquid.xyz/ws"
DEFAULT_OUTPUT = Path("data/research/route30_phase2a")
RESEARCH_ID = "route30_phase2a_validated_microstructure_capture"
SCHEMA_VERSION = 1
COLLECTOR_VERSION = "phase2a-ws-v1.1"


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _str(value):
    return None if value is None else str(value)


def documented_aggressor_sign(raw_side):
    """Return the documented sign, without enabling it for research output."""
    normalized = str(raw_side).upper() if raw_side is not None else None
    return {"B": 1, "A": -1}.get(normalized)


def utc_iso(timestamp_ms):
    return datetime.fromtimestamp(int(timestamp_ms) / 1000, tz=timezone.utc).isoformat()


def append_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n")


def normalize_trade(payload, *, captured_at_ms, session_id):
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "raw_trade",
        "venue": "hyperliquid",
        "symbol": _str(payload.get("coin")),
        "exchange_trade_id": _str(payload.get("tid")),
        "exchange_timestamp_ms": _int(payload.get("time")),
        "local_capture_timestamp_ms": int(captured_at_ms),
        "price": _str(payload.get("px")),
        "quantity": _str(payload.get("sz")),
        "raw_side": _str(payload.get("side")),
        "aggressor_side": None,
        "aggressor_side_semantics_documented": True,
        "aggressor_side_validated": False,
        "event_origin": "live",
        "timestamp_source": "exchange_trade_time",
        "exchange_timestamp_available": True,
        "collector_version": COLLECTOR_VERSION,
        "raw_payload_hash": _hash(payload),
        "raw_payload": payload,
        "websocket_session_id": session_id,
    }


def normalize_asset_context(payload, *, captured_at_ms, session_id):
    ctx = payload.get("ctx") if isinstance(payload, dict) else {}
    ctx = ctx if isinstance(ctx, dict) else {}
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "raw_asset_context",
        "venue": "hyperliquid",
        "symbol": _str(payload.get("coin")),
        "exchange_timestamp_ms": _int(payload.get("time")),
        "timestamp_source": "exchange_payload_time" if payload.get("time") is not None else "local_capture_clock",
        "exchange_timestamp_available": payload.get("time") is not None,
        "local_capture_timestamp_ms": int(captured_at_ms),
        "open_interest": _str(ctx.get("openInterest")),
        "oi_unit": "base_asset_units_unspecified_by_capture",
        "contract_specification": None,
        "mark_px": _str(ctx.get("markPx")),
        "oracle_px": _str(ctx.get("oraclePx")),
        "event_origin": "live",
        "collector_version": COLLECTOR_VERSION,
        "aggressor_side_semantics_documented": True,
        "aggressor_side_runtime_validated": False,
        "raw_payload_hash": _hash(payload),
        "raw_payload": payload,
        "websocket_session_id": session_id,
    }


def normalize_bbo(payload, *, captured_at_ms, session_id):
    bbo = payload.get("bbo") if isinstance(payload, dict) else []
    bid = bbo[0] if isinstance(bbo, list) and len(bbo) > 0 and isinstance(bbo[0], dict) else None
    ask = bbo[1] if isinstance(bbo, list) and len(bbo) > 1 and isinstance(bbo[1], dict) else None
    return {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "raw_bbo",
        "venue": "hyperliquid",
        "symbol": _str(payload.get("coin")),
        "exchange_timestamp_ms": _int(payload.get("time")),
        "local_capture_timestamp_ms": int(captured_at_ms),
        "event_origin": "live",
        "timestamp_source": "exchange_bbo_time" if payload.get("time") is not None else "local_capture_clock",
        "exchange_timestamp_available": payload.get("time") is not None,
        "collector_version": COLLECTOR_VERSION,
        "best_bid": _str(bid.get("px")) if bid else None,
        "bid_size": _str(bid.get("sz")) if bid else None,
        "best_ask": _str(ask.get("px")) if ask else None,
        "ask_size": _str(ask.get("sz")) if ask else None,
        "raw_payload_hash": _hash(payload),
        "raw_payload": payload,
        "websocket_session_id": session_id,
    }


@dataclass
class CaptureState:
    session_id: str
    last_trade_key: dict[str, tuple] = field(default_factory=dict)
    seen_trade_keys: set[tuple] = field(default_factory=set)
    last_exchange_time: dict[str, int] = field(default_factory=dict)
    duplicate_count: int = 0
    out_of_order_count: int = 0


class Phase2ACollector:
    def __init__(self, output_dir=DEFAULT_OUTPUT, coins=DEFAULT_COINS, ws_url=DEFAULT_WS_URL, duration_seconds=7 * 24 * 3600, bbo=True, aggressor_side_runtime_validated=False):
        self.output_dir = Path(output_dir)
        self.coins = tuple(sorted({str(coin).upper() for coin in coins}))
        self.ws_url = ws_url
        self.duration_seconds = float(duration_seconds)
        self.bbo = bool(bbo)
        self.aggressor_side_runtime_validated = bool(aggressor_side_runtime_validated)
        self.state = CaptureState(session_id=str(uuid.uuid4()))
        self.started_at_ms = int(time.time() * 1000)

    def write_manifest(self, status="initialized"):
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "status": status,
            "venue": "hyperliquid",
            "market_type": "perpetual",
            "symbols": list(self.coins),
            "capture_mode": "websocket_streaming",
            "websocket_url": self.ws_url,
            "timezone": "UTC",
            "planned_duration_seconds": self.duration_seconds,
            "raw_files": ["trades.jsonl", "asset_context.jsonl", "bbo.jsonl", "collector_events.jsonl"],
            "derived_files": ["buckets_1m.jsonl", "buckets_5m.jsonl", "buckets_15m.jsonl", "coverage_audit.json", "gap_report.json", "timestamp_alignment_report.json", "duplicate_out_of_order_report.json", "symbol_coverage.json"],
            "aggressor_side_validated": False,
            "aggressor_side_semantics_documented": True,
            "aggressor_side_runtime_validated": self.aggressor_side_runtime_validated,
            "collector_version": COLLECTOR_VERSION,
            "formal_timing_study_run": False,
            "execution_authorized": False,
            "paper_live_modified": False,
            "notes": [
                "Raw records are append-only and preserve exchange plus local capture timestamps.",
                "Raw side is retained; signed flow is disabled until the mapping audit passes.",
                "Disconnects and unfilled intervals are recorded as explicit gap events.",
                "No missing interval is interpreted as zero trading volume.",
            ],
        }
        self.output_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def record_event(self, event_type, **fields):
        now = int(time.time() * 1000)
        append_jsonl(self.output_dir / "collector_events.jsonl", [{
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "record_type": "collector_event",
            "event_type": event_type,
            "event_timestamp_ms": now,
            "event_timestamp": utc_iso(now),
            "session_id": self.state.session_id,
            "orders_enabled": False,
            **fields,
        }])

    def handle_message(self, message):
        if not isinstance(message, dict):
            return
        now = int(time.time() * 1000)
        channel = message.get("channel")
        data = message.get("data")
        if channel == "trades":
            rows = data if isinstance(data, list) else [data]
            for payload in rows:
                if not isinstance(payload, dict):
                    continue
                row = normalize_trade(payload, captured_at_ms=now, session_id=self.state.session_id)
                key = (row["symbol"], row["exchange_timestamp_ms"], row["exchange_trade_id"])
                if key in self.state.seen_trade_keys:
                    self.state.duplicate_count += 1
                    self.record_event("duplicate_trade", symbol=row["symbol"], trade_key=key)
                    continue
                previous = self.state.last_exchange_time.get(row["symbol"])
                if previous is not None and row["exchange_timestamp_ms"] is not None and row["exchange_timestamp_ms"] < previous:
                    self.state.out_of_order_count += 1
                    self.record_event("out_of_order_trade", symbol=row["symbol"], previous_exchange_timestamp_ms=previous, exchange_timestamp_ms=row["exchange_timestamp_ms"])
                if row["exchange_timestamp_ms"] is not None:
                    self.state.last_exchange_time[row["symbol"]] = max(previous or row["exchange_timestamp_ms"], row["exchange_timestamp_ms"])
                self.state.seen_trade_keys.add(key)
                append_jsonl(self.output_dir / "trades.jsonl", [row])
        elif channel == "activeAssetCtx" and isinstance(data, dict):
            append_jsonl(self.output_dir / "asset_context.jsonl", [normalize_asset_context(data, captured_at_ms=now, session_id=self.state.session_id)])
        elif channel == "bbo" and isinstance(data, dict):
            append_jsonl(self.output_dir / "bbo.jsonl", [normalize_bbo(data, captured_at_ms=now, session_id=self.state.session_id)])

    def subscriptions(self):
        subscriptions = []
        for coin in self.coins:
            subscriptions.extend([
                {"type": "trades", "coin": coin},
                {"type": "activeAssetCtx", "coin": coin},
            ])
            if self.bbo:
                subscriptions.append({"type": "bbo", "coin": coin})
        return subscriptions

    def run(self):
        try:
            import websocket
        except ImportError as exc:
            raise RuntimeError("websocket-client is required for Phase 2A capture; install declared requirements first") from exc
        self.write_manifest("starting")
        deadline = time.monotonic() + self.duration_seconds
        reconnect_number = 0
        open_gap_start = None
        while time.monotonic() < deadline:
            session_started = int(time.time() * 1000)
            self.state.session_id = str(uuid.uuid4())
            try:
                connection = websocket.create_connection(self.ws_url, timeout=30)
                connection.settimeout(5)
                reconnect_number += 1
                self.record_event("connect", reconnect_number=reconnect_number, session_id=self.state.session_id)
                if open_gap_start is not None:
                    self.record_event("gap_close", session_id=self.state.session_id, gap_start_timestamp_ms=open_gap_start, gap_end_timestamp_ms=int(time.time() * 1000))
                    open_gap_start = None
                for subscription in self.subscriptions():
                    connection.send(json.dumps({"method": "subscribe", "subscription": subscription}))
                last_heartbeat = time.monotonic()
                while time.monotonic() < deadline:
                    try:
                        raw = connection.recv()
                    except websocket.WebSocketTimeoutException:
                        raw = None
                    if time.monotonic() - last_heartbeat >= 30:
                        self.record_event("heartbeat", session_id=self.state.session_id)
                        last_heartbeat = time.monotonic()
                    if raw is None:
                        continue
                    self.handle_message(json.loads(raw))
                connection.close()
                break
            except Exception as exc:
                disconnected = int(time.time() * 1000)
                self.record_event("disconnect", session_id=self.state.session_id, disconnect_timestamp_ms=disconnected, session_start_timestamp_ms=session_started, error=str(exc))
                if time.monotonic() < deadline:
                    open_gap_start = disconnected
                    self.record_event("gap_open", session_id=self.state.session_id, gap_start_timestamp_ms=disconnected)
                    time.sleep(min(30.0, max(1.0, deadline - time.monotonic())))
        self.record_event("capture_stop", duplicate_count=self.state.duplicate_count, out_of_order_count=self.state.out_of_order_count)
        self.write_manifest("raw_capture_complete")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--coins", default=",".join(DEFAULT_COINS))
    parser.add_argument("--duration-seconds", type=float, default=7 * 24 * 3600)
    parser.add_argument("--no-bbo", action="store_true")
    parser.add_argument("--aggressor-side-runtime-validated", action="store_true")
    parser.add_argument("--init-only", action="store_true")
    args = parser.parse_args(argv)
    coins = tuple(item.strip().upper() for item in args.coins.split(",") if item.strip())
    collector = Phase2ACollector(args.output_dir, coins=coins, duration_seconds=args.duration_seconds, bbo=not args.no_bbo, aggressor_side_runtime_validated=args.aggressor_side_runtime_validated)
    if args.init_only:
        collector.write_manifest("initialized")
        print(json.dumps({"research_id": RESEARCH_ID, "status": "initialized", "formal_timing_study_run": False}, indent=2))
        return 0
    collector.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

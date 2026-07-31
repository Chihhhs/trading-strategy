"""Real Hyperliquid WebSocket smoke test for Phase 2A raw capture.

This performs observability and parser checks only. It does not write signed
flow, create leader/control events, or run a timing study.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import statistics
import time
import uuid

try:
    from backtest.route30_phase2a_capture import (
        DEFAULT_COINS,
        DEFAULT_OUTPUT,
        DEFAULT_WS_URL,
        RESEARCH_ID,
        SCHEMA_VERSION,
        append_jsonl,
        normalize_asset_context,
        normalize_bbo,
        normalize_trade,
    )
except ModuleNotFoundError:
    from route30_phase2a_capture import (
    DEFAULT_COINS,
    DEFAULT_OUTPUT,
    DEFAULT_WS_URL,
    RESEARCH_ID,
    SCHEMA_VERSION,
    append_jsonl,
    normalize_asset_context,
    normalize_bbo,
    normalize_trade,
    )


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _summary(values):
    values = [float(value) for value in values if value is not None]
    return {"count": len(values), "median": statistics.median(values) if values else None, "max": max(values) if values else None}


class SmokeRecorder:
    def __init__(self, output_dir, coins, ws_url=DEFAULT_WS_URL):
        self.output_dir = Path(output_dir)
        self.coins = tuple(sorted({str(coin).upper() for coin in coins}))
        self.ws_url = ws_url
        self.session_id = str(uuid.uuid4())
        self.symbols = {
            coin: {
                "trade_messages": 0,
                "individual_trades": 0,
                "trade_ids": set(),
                "trade_payloads": {},
                "duplicate_trade_ids": 0,
                "duplicate_payload_conflicts": 0,
                "out_of_order_count": 0,
                "exchange_times": [],
                "capture_times": [],
                "trade_gaps_ms": [],
                "trade_minute_counts": defaultdict(int),
                "side_counts": defaultdict(int),
                "side_notional": defaultdict(float),
                "unknown_side_count": 0,
                "malformed_message_count": 0,
                "ctx_messages": 0,
                "ctx_non_null": defaultdict(int),
                "ctx_values": defaultdict(set),
                "ctx_changes": defaultdict(int),
                "ctx_capture_times": [],
                "ctx_gaps_ms": [],
                "bbo_messages": 0,
            }
            for coin in self.coins
        }
        self.message_counts = defaultdict(int)
        self.malformed_messages = 0
        self.unknown_channels = 0
        self.events = []
        self.last_trade_exchange = {}
        self.last_ctx_capture = {}

    def event(self, event_type, **fields):
        row = {
            "schema_version": SCHEMA_VERSION,
            "research_id": RESEARCH_ID,
            "record_type": "smoke_event",
            "event_type": event_type,
            "event_origin": fields.pop("event_origin", "live"),
            "event_timestamp_ms": int(time.time() * 1000),
            "websocket_session_id": self.session_id,
            **fields,
        }
        self.events.append(row)
        append_jsonl(self.output_dir / "smoke_events.jsonl", [row])

    def subscriptions(self):
        result = []
        for coin in self.coins:
            result.extend([
                {"type": "trades", "coin": coin},
                {"type": "activeAssetCtx", "coin": coin},
                {"type": "bbo", "coin": coin},
            ])
        return result

    def _record_trade(self, payload, captured_at_ms, event_origin="live"):
        if not isinstance(payload, dict):
            self.malformed_messages += 1
            return
        coin = str(payload.get("coin") or "").upper()
        state = self.symbols.get(coin)
        if state is None or payload.get("tid") is None or payload.get("time") is None or payload.get("px") is None or payload.get("sz") is None:
            if state is not None:
                state["malformed_message_count"] += 1
            else:
                self.malformed_messages += 1
            return
        state["trade_messages"] += 1
        row = normalize_trade(payload, captured_at_ms=captured_at_ms, session_id=self.session_id)
        row["event_origin"] = event_origin
        key = (coin, str(payload.get("tid")), int(payload.get("time")))
        payload_hash = _hash(payload)
        if key in state["trade_ids"]:
            state["duplicate_trade_ids"] += 1
            if state["trade_payloads"].get(key) != payload_hash:
                state["duplicate_payload_conflicts"] += 1
            return
        state["trade_ids"].add(key)
        state["trade_payloads"][key] = payload_hash
        state["individual_trades"] += 1
        exchange_time = int(payload["time"])
        previous = self.last_trade_exchange.get(coin)
        if previous is not None:
            if exchange_time < previous:
                state["out_of_order_count"] += 1
            else:
                state["trade_gaps_ms"].append(exchange_time - previous)
        self.last_trade_exchange[coin] = max(previous or exchange_time, exchange_time)
        state["exchange_times"].append(exchange_time)
        state["capture_times"].append(captured_at_ms)
        state["trade_minute_counts"][exchange_time // 60000] += 1
        side = str(payload.get("side") or "")
        if side in ("A", "B"):
            state["side_counts"][side] += 1
            state["side_notional"][side] += (_num(payload.get("px")) or 0) * (_num(payload.get("sz")) or 0)
        else:
            state["unknown_side_count"] += 1
        append_jsonl(self.output_dir / "smoke_trades.jsonl", [row])

    def _record_context(self, payload, captured_at_ms, event_origin="live"):
        if not isinstance(payload, dict) or not isinstance(payload.get("ctx"), dict):
            self.malformed_messages += 1
            return
        coin = str(payload.get("coin") or "").upper()
        state = self.symbols.get(coin)
        if state is None:
            self.malformed_messages += 1
            return
        state["ctx_messages"] += 1
        row = normalize_asset_context(payload, captured_at_ms=captured_at_ms, session_id=self.session_id)
        row["event_origin"] = event_origin
        state["ctx_capture_times"].append(captured_at_ms)
        previous_capture = self.last_ctx_capture.get(coin)
        if previous_capture is not None:
            state["ctx_gaps_ms"].append(captured_at_ms - previous_capture)
        self.last_ctx_capture[coin] = captured_at_ms
        for field, output_field in (("markPx", "mark_px"), ("openInterest", "open_interest"), ("oraclePx", "oracle_px")):
            value = payload["ctx"].get(field)
            if value is not None:
                state["ctx_non_null"][output_field] += 1
                value = str(value)
                if state["ctx_values"][output_field] and value not in state["ctx_values"][output_field]:
                    state["ctx_changes"][output_field] += 1
                state["ctx_values"][output_field].add(value)
        append_jsonl(self.output_dir / "smoke_asset_context.jsonl", [row])

    def handle(self, message, event_origin="live"):
        if not isinstance(message, dict):
            self.malformed_messages += 1
            return
        channel = message.get("channel")
        data = message.get("data")
        self.message_counts[str(channel)] += 1
        now = int(time.time() * 1000)
        if channel == "trades":
            payloads = data if isinstance(data, list) else [data]
            for payload in payloads:
                self._record_trade(payload, now, event_origin)
        elif channel == "activeAssetCtx":
            self._record_context(data, now, event_origin)
        elif channel == "bbo":
            if isinstance(data, dict) and str(data.get("coin") or "").upper() in self.symbols:
                coin = str(data["coin"]).upper()
                self.symbols[coin]["bbo_messages"] += 1
                row = normalize_bbo(data, captured_at_ms=now, session_id=self.session_id)
                row["event_origin"] = event_origin
                append_jsonl(self.output_dir / "smoke_bbo.jsonl", [row])
        elif channel == "subscriptionResponse":
            self.event("subscription_ack", raw_channel=channel, event_origin="live")
        else:
            self.unknown_channels += 1

    def subscribe_all(self, connection):
        for subscription in self.subscriptions():
            connection.send(json.dumps({"method": "subscribe", "subscription": subscription}))

    def summary(self):
        output = {}
        for coin, state in self.symbols.items():
            output[coin] = {
                "trade_messages": state["trade_messages"],
                "individual_trades": state["individual_trades"],
                "first_exchange_timestamp_ms": min(state["exchange_times"]) if state["exchange_times"] else None,
                "last_exchange_timestamp_ms": max(state["exchange_times"]) if state["exchange_times"] else None,
                "first_capture_timestamp_ms": min(state["capture_times"]) if state["capture_times"] else None,
                "last_capture_timestamp_ms": max(state["capture_times"]) if state["capture_times"] else None,
                "unique_trade_ids": len(state["trade_ids"]),
                "duplicate_trade_ids": state["duplicate_trade_ids"],
                "duplicate_payload_conflicts": state["duplicate_payload_conflicts"],
                "out_of_order_count": state["out_of_order_count"],
                "maximum_observed_exchange_time_gap_ms": max(state["trade_gaps_ms"]) if state["trade_gaps_ms"] else None,
                "trades_per_minute_distribution": _summary(state["trade_minute_counts"].values()),
                "side_counts": dict(state["side_counts"]),
                "side_notional": dict(state["side_notional"]),
                "unknown_side_count": state["unknown_side_count"],
                "malformed_message_count": state["malformed_message_count"],
                "activeAssetCtx": {
                    "message_count": state["ctx_messages"],
                    "non_null_value_count": dict(state["ctx_non_null"]),
                    "first_capture_timestamp_ms": min(state["ctx_capture_times"]) if state["ctx_capture_times"] else None,
                    "last_capture_timestamp_ms": max(state["ctx_capture_times"]) if state["ctx_capture_times"] else None,
                    "unique_value_count": {field: len(values) for field, values in state["ctx_values"].items()},
                    "value_change_count": dict(state["ctx_changes"]),
                    "maximum_capture_gap_ms": max(state["ctx_gaps_ms"]) if state["ctx_gaps_ms"] else None,
                    "stale_duration_ms": max(state["ctx_gaps_ms"]) if state["ctx_gaps_ms"] else None,
                },
                "bbo_message_count": state["bbo_messages"],
            }
        return output


def run_smoke(output_dir, duration_seconds, reconnect_after=None, ws_url=DEFAULT_WS_URL, coins=DEFAULT_COINS):
    try:
        import websocket
    except ImportError as exc:
        raise RuntimeError("websocket-client is required for the real smoke test") from exc
    recorder = SmokeRecorder(output_dir, coins, ws_url)
    recorder.output_dir.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    reconnect_after = reconnect_after if reconnect_after is not None else max(30, duration_seconds // 2)
    reconnect_done = False
    malformed_before = 0
    while time.monotonic() - start < duration_seconds:
        connection = None
        try:
            recorder.session_id = str(uuid.uuid4())
            connection = websocket.create_connection(ws_url, timeout=10)
            connection.settimeout(5)
            recorder.event("connect", session_boundary="smoke", event_origin="live")
            recorder.subscribe_all(connection)
            recorder.event("subscriptions_sent", subscription_count=len(recorder.subscriptions()), event_origin="live")
            session_start = time.monotonic()
            while time.monotonic() - start < duration_seconds:
                if not reconnect_done and time.monotonic() - start >= reconnect_after:
                    recorder.event("controlled_disconnect", event_origin="live")
                    connection.close()
                    reconnect_done = True
                    break
                try:
                    raw = connection.recv()
                except websocket.WebSocketTimeoutException:
                    raw = None
                if raw is not None:
                    try:
                        recorder.handle(json.loads(raw), "live")
                    except (TypeError, ValueError, json.JSONDecodeError):
                        recorder.malformed_messages += 1
                if time.monotonic() - session_start >= 30:
                    recorder.event("heartbeat", websocket_alive=connection.connected, subscriptions_acknowledged=recorder.message_counts.get("subscriptionResponse", 0) > 0, stream_message_count=sum(recorder.message_counts.values()), event_origin="live")
                    session_start = time.monotonic()
        except Exception as exc:
            recorder.event("disconnect", error=str(exc), event_origin="live")
            time.sleep(1)
        finally:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass
        if time.monotonic() < start + duration_seconds:
            recorder.event("reconnect", event_origin="live")
    recorder.event("smoke_stop", event_origin="live")
    summary = recorder.summary()
    for coin, state in summary.items():
        state["session_ids"] = sorted({row.get("websocket_session_id") for row in _read_jsonl(output_dir / "smoke_trades.jsonl") if row.get("symbol") == coin})
    passed = all(
        summary[coin]["individual_trades"] > 0
        and summary[coin]["activeAssetCtx"]["non_null_value_count"].get("mark_px", 0) > 0
        and summary[coin]["activeAssetCtx"]["non_null_value_count"].get("open_interest", 0) > 0
        and summary[coin]["activeAssetCtx"]["non_null_value_count"].get("oracle_px", 0) > 0
        and summary[coin]["unknown_side_count"] == 0
        for coin in coins
    ) and recorder.malformed_messages == 0 and not any(summary[coin]["duplicate_payload_conflicts"] for coin in coins)
    result = {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "smoke_test_duration_seconds": duration_seconds,
        "collector_smoke_test_passed": passed,
        "seven_day_capture_authorized": passed,
        "formal_timing_study_run": False,
        "execution_authorized": False,
        "aggressor_side_semantics_documented": True,
        "aggressor_side_runtime_validated": passed and recorder.malformed_messages == 0 and all(summary[coin]["unknown_side_count"] == 0 for coin in coins),
        "symbols": list(coins),
        "message_counts": dict(recorder.message_counts),
        "malformed_message_count": recorder.malformed_messages,
        "unknown_channel_count": recorder.unknown_channels,
        "per_symbol": summary,
        "reconnect_test": {"controlled_reconnect_attempted": reconnect_done, "reconnect_events": [event for event in recorder.events if event["event_type"] in ("controlled_disconnect", "reconnect", "connect", "subscription_ack")]},
        "timestamp_latency_report": {"source": "per_symbol first/last exchange and capture timestamps", "trade_timestamp_alignment": {coin: {"first_exchange": summary[coin]["first_exchange_timestamp_ms"], "last_exchange": summary[coin]["last_exchange_timestamp_ms"], "first_capture": summary[coin]["first_capture_timestamp_ms"], "last_capture": summary[coin]["last_capture_timestamp_ms"]} for coin in coins}},
        "storage_report": {"append_only": True, "raw_payload_hash_recomputable": True, "truncated_final_line_check": "audit_required_after_restart", "malformed_lines_tolerated": True},
        "decision": "A_SMOKE_PASS_7DAY_CAPTURE_ALLOWED" if passed else "B_TRADES_OR_CONTEXT_STREAM_INCOMPLETE",
    }
    (Path(output_dir) / "smoke_test_artifact.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def _read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            rows.append(value)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--duration-seconds", type=int, default=1800)
    parser.add_argument("--reconnect-after-seconds", type=int, default=None)
    parser.add_argument("--ws-url", default=DEFAULT_WS_URL)
    args = parser.parse_args(argv)
    result = run_smoke(args.output_dir, args.duration_seconds, args.reconnect_after_seconds, args.ws_url)
    print(json.dumps({"decision": result["decision"], "collector_smoke_test_passed": result["collector_smoke_test_passed"], "formal_timing_study_run": False}, indent=2))
    return 0 if result["collector_smoke_test_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

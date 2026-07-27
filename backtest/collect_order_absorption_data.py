"""Capture public Hyperliquid L2 and recent-trade records for research only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trading_strategy.backtest.order_absorption import (
    RESEARCH_ID,
    append_jsonl,
    build_collector_log,
    normalize_l2_snapshot,
    normalize_recent_trades,
    write_qa_report,
)


INFO_URL = "https://api.hyperliquid.xyz/info"


def post_info(payload: dict, *, timeout: float = 10.0, url: str = INFO_URL):
    request = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "trading-strategy-research"},
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _write_manifest(output_dir: Path, coins: tuple[str, ...], interval_seconds: float, duration_seconds: float) -> None:
    manifest = {
        "schema_version": 1,
        "research_id": RESEARCH_ID,
        "status": "collecting",
        "source": "Hyperliquid public info endpoint",
        "venue": "hyperliquid",
        "market_type": "perpetual",
        "coins": list(coins),
        "capture_mode": "bounded_rest_polling",
        "interval_seconds": interval_seconds,
        "duration_seconds": duration_seconds,
        "timezone": "UTC",
        "raw_files": ["l2_snapshots.jsonl", "trades.jsonl"],
        "log_file": "collector_log.jsonl",
        "event_file": "event_ledger.jsonl",
        "orders_enabled": False,
        "identity_claims": False,
        "notes": [
            "REST recentTrades is a polling sample, not a complete historical tape.",
            "Exchange side is preserved as raw metadata; aggressive-side mapping is a separate research step.",
            "Do not mix this dataset with legacy data/l2_observations or paper/live ledgers.",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output_dir / "event_ledger.jsonl").touch()


def collect_once(coins: tuple[str, ...], output_dir: Path, *, request_json=post_info, seen_trade_ids: set[str] | None = None) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "event_ledger.jsonl").touch()
    seen_trade_ids = seen_trade_ids if seen_trade_ids is not None else set()
    summaries = []
    for coin in coins:
        captured_at_ms = int(time.time() * 1000)
        l2_status = "error"
        trades_status = "error"
        l2_count = 0
        trade_count = 0
        error = None
        try:
            l2_payload = request_json({"type": "l2Book", "coin": coin})
            if not isinstance(l2_payload, dict) or "levels" not in l2_payload:
                raise ValueError("invalid l2Book payload")
            l2_count = append_jsonl(output_dir / "l2_snapshots.jsonl", [normalize_l2_snapshot(l2_payload, coin, captured_at_ms=captured_at_ms)])
            l2_status = "ok"
        except Exception as exc:  # research capture must log and continue per coin
            error = f"l2Book: {exc}"
        try:
            trades_payload = request_json({"type": "recentTrades", "coin": coin})
            if not isinstance(trades_payload, list):
                raise ValueError("invalid recentTrades payload")
            trade_records = normalize_recent_trades(trades_payload, coin, captured_at_ms=captured_at_ms)
            new_records = [row for row in trade_records if row["trade_id"] not in seen_trade_ids]
            seen_trade_ids.update(row["trade_id"] for row in new_records)
            trade_count = append_jsonl(output_dir / "trades.jsonl", new_records)
            trades_status = "ok"
        except Exception as exc:  # research capture must log and continue per coin
            error = f"{error}; recentTrades: {exc}" if error else f"recentTrades: {exc}"
        summaries.append(build_collector_log(coin=coin, captured_at_ms=captured_at_ms, l2_status=l2_status, trades_status=trades_status, l2_count=l2_count, trade_count=trade_count, error=error))
    append_jsonl(output_dir / "collector_log.jsonl", summaries)
    return {"research_id": RESEARCH_ID, "coins": list(coins), "cycles": summaries, "orders_enabled": False}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="collect_order_absorption_data")
    parser.add_argument("--coins", default="BTC", help="Comma-separated Hyperliquid perp coins")
    parser.add_argument("--output-dir", default="data/research/order_absorption_v1")
    parser.add_argument("--interval-seconds", type=float, default=5.0)
    parser.add_argument("--duration-seconds", type=float, default=30.0)
    args = parser.parse_args(argv)
    if args.interval_seconds <= 0 or args.duration_seconds < 0:
        parser.error("interval must be positive and duration must be non-negative")
    coins = tuple(sorted({coin.strip().upper() for coin in args.coins.split(",") if coin.strip()}))
    if not coins:
        parser.error("at least one coin is required")
    output_dir = Path(args.output_dir)
    _write_manifest(output_dir, coins, args.interval_seconds, args.duration_seconds)
    seen_trade_ids: set[str] = set()
    started = time.monotonic()
    cycles = 0
    while True:
        collect_once(coins, output_dir, seen_trade_ids=seen_trade_ids)
        cycles += 1
        if time.monotonic() - started >= args.duration_seconds:
            break
        time.sleep(max(0.0, args.interval_seconds - (time.monotonic() - started) % args.interval_seconds))
    print(json.dumps({"research_id": RESEARCH_ID, "output_dir": str(output_dir), "cycles": cycles, "orders_enabled": False}, sort_keys=True))
    write_qa_report(output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

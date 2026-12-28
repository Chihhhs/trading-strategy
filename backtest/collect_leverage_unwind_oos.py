"""Collect a frozen, research-only OOS input window for leverage-unwind study."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

try:
    from backtest.fetch_derivatives_data import _fetch_bybit_open_interest
except ModuleNotFoundError:
    from fetch_derivatives_data import _fetch_bybit_open_interest


COINS = ("BTC", "ETH", "BNB", "SOL", "XRP", "DOGE", "ADA", "LINK")
BAR_MS = 15 * 60 * 1000
DAY_MS = 24 * 60 * 60 * 1000
BINANCE_KLINES = "https://api.binance.com/api/v3/klines"


def _fetch_price(coin, start_ms, end_ms):
    rows = []
    cursor = int(start_ms)
    while cursor < int(end_ms):
        query = urlencode({"symbol": f"{coin}USDT", "interval": "15m", "startTime": cursor, "endTime": int(end_ms) - 1, "limit": 1000})
        with urlopen(f"{BINANCE_KLINES}?{query}", timeout=30) as response:
            page = json.loads(response.read().decode("utf-8"))
        if not page:
            break
        rows.extend({"open_time": int(item[0]), "time": int(item[0]), "open": float(item[1]), "high": float(item[2]), "low": float(item[3]), "close": float(item[4]), "volume": float(item[5]), "quote_volume": float(item[7])} for item in page)
        next_cursor = int(page[-1][0]) + BAR_MS
        if next_cursor <= cursor:
            break
        cursor = next_cursor
        time.sleep(0.05)
    return rows


def collect(*, oos_start, end, output, coins=COINS):
    oos_start_ms = int(oos_start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    warmup_start_ms = oos_start_ms - 30 * DAY_MS
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    prices = {}
    oi = {}
    diagnostics = {}
    for coin in coins:
        prices[coin] = _fetch_price(coin, warmup_start_ms, end_ms)
        oi_rows = _fetch_bybit_open_interest(f"{coin}USDT", warmup_start_ms, end_ms)
        oi[coin] = [{"time": int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000), "open_interest": value} for day, value in sorted(oi_rows.items())]
        diagnostics[coin] = {"price_bars": len(prices[coin]), "oi_bars": len(oi[coin]), "price_first": prices[coin][0]["time"] if prices[coin] else None, "price_last": prices[coin][-1]["time"] if prices[coin] else None}
    (output / "price_15m.json").write_text(json.dumps(prices, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "oi_daily.json").write_text(json.dumps(oi, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest = {"research_id": "matched_long_unwind_control_v1", "oos_start": oos_start.isoformat(), "end": end.isoformat(), "warmup_start": datetime.fromtimestamp(warmup_start_ms / 1000, timezone.utc).isoformat(), "coins": list(coins), "price_source": "Binance spot 15m klines", "oi_source": "Bybit linear daily open interest", "results_must_filter_timestamp_gte_oos_start": True, "diagnostics": diagnostics}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oos-start", default="2026-07-10T12:45:00+00:00")
    parser.add_argument("--end", default=None, help="UTC ISO timestamp; defaults to now")
    parser.add_argument("--output", default="data/research/leverage_unwind_oos_2026-07-10")
    args = parser.parse_args(argv)
    oos_start = datetime.fromisoformat(args.oos_start).astimezone(timezone.utc)
    end = datetime.fromisoformat(args.end).astimezone(timezone.utc) if args.end else datetime.now(timezone.utc)
    print(json.dumps(collect(oos_start=oos_start, end=end, output=args.output), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

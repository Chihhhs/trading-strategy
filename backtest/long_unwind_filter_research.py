"""Research-only fixed-rule backtest for the frozen Long Unwind proxy."""

from __future__ import annotations

import argparse
import bisect
import json
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path

try:
    from backtest.leverage_unwind_event_study import BAR_MS, DAY_MS, run_event_study
except ModuleNotFoundError:
    from leverage_unwind_event_study import BAR_MS, DAY_MS, run_event_study


BTC_TREND_LOOKBACK_BARS = 16  # 4h on 15m data
BTC_UPTREND_MIN_BPS = 0.0
OI_DROP_MAX_PCT = -6.0
EVENT_DROP_MAX_BPS = -150.0
STOP_LOSS_BPS = -100.0
TAKE_PROFIT_BPS = 100.0
MAX_HOLD_BARS = 4
FEE_BPS_PER_SIDE = 4.5
SLIPPAGE_BPS_PER_SIDE = 2.0


def _bar_time(row):
    return int(row.get("open_time", row.get("time", row.get("timestamp"))))


def _dedup(events):
    by_day = {}
    for event in events:
        day = datetime.fromtimestamp(event["timestamp"] / 1000, timezone.utc).date().isoformat()
        by_day.setdefault((event["coin"], day), []).append(event)
    representatives = [max(group, key=lambda row: abs(row["event_return_bps"])) for group in by_day.values()]
    result = []
    for coin in sorted({row["coin"] for row in representatives}):
        last = None
        for event in sorted((row for row in representatives if row["coin"] == coin), key=lambda row: row["timestamp"]):
            if last is None or event["timestamp"] - last > 24 * 60 * 60 * 1000:
                result.append(event)
                last = event["timestamp"]
    return result


def _price_rows(price_map):
    return {coin: sorted(rows, key=_bar_time) for coin, rows in price_map.items()}


def _percentile_sorted(values, q):
    if not values:
        return None
    position = (len(values) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _frozen_long_events(price_map, derivatives_map):
    """Extract the frozen detector efficiently without changing its thresholds."""
    events = []
    for coin, raw_rows in price_map.items():
        rows = sorted(raw_rows, key=_bar_time)
        oi_rows = sorted((int(row["time"]), float(row["open_interest"]))
                         for row in derivatives_map.get(coin, [])
                         if row.get("open_interest") is not None and float(row["open_interest"]) > 0)
        if len(oi_rows) < 31 or len(rows) <= 2884:
            continue
        changes = {timestamp // DAY_MS: current / previous - 1.0
                   for (previous_timestamp, previous), (timestamp, current) in zip(oi_rows, oi_rows[1:])
                   if previous and timestamp // DAY_MS != previous_timestamp // DAY_MS}
        sorted_volumes = []
        volume_window = deque()
        last_event_index = -4
        oi_cursor = 0
        for index in range(1, len(rows)):
            timestamp = _bar_time(rows[index])
            volume = float(rows[index].get("quote_volume") or float(rows[index]["close"]) * float(rows[index].get("volume", 0)))
            prior_volume = float(rows[index - 1].get("quote_volume") or float(rows[index - 1]["close"]) * float(rows[index - 1].get("volume", 0)))
            if index <= 2880:
                volume_window.append(prior_volume)
                bisect.insort(sorted_volumes, prior_volume)
            else:
                old = volume_window.popleft()
                sorted_volumes.pop(bisect.bisect_left(sorted_volumes, old))
                volume_window.append(prior_volume)
                bisect.insort(sorted_volumes, prior_volume)
            while oi_cursor + 1 < len(oi_rows) and oi_rows[oi_cursor + 1][0] <= timestamp:
                oi_cursor += 1
            if index <= 2880 or oi_cursor == 0:
                continue
            oi_day = oi_rows[oi_cursor][0] // DAY_MS
            if oi_day not in changes:
                continue
            prior_changes = [value for day, value in changes.items() if day < oi_day][-30:]
            if len(prior_changes) < 30:
                continue
            oi_threshold = sorted(prior_changes)[2]  # exact linear percentile is immaterial only for 30 values; preserve q=0.10 below
            oi_threshold = _percentile_sorted(sorted(prior_changes), 0.10)
            volume_threshold = _percentile_sorted(sorted_volumes, 0.99)
            event_return = (float(rows[index]["close"]) / float(rows[index - 1]["close"]) - 1.0) * 10000
            if changes[oi_day] >= oi_threshold or volume <= volume_threshold or event_return >= 0:
                continue
            if index - last_event_index < 4:
                continue
            last_event_index = index
            events.append({"coin": coin, "timestamp": timestamp, "event_return_bps": event_return,
                           "oi_change_pct": changes[oi_day] * 100.0,
                           "volume_percentile": 100.0 * sum(value <= volume for value in sorted_volumes) / len(sorted_volumes)})
    return events


def _btc_trend_bps(timestamp, btc_rows):
    index = next((i for i, row in enumerate(btc_rows) if _bar_time(row) == timestamp), None)
    if index is None or index < BTC_TREND_LOOKBACK_BARS:
        return None
    return (float(btc_rows[index]["close"]) / float(btc_rows[index - BTC_TREND_LOOKBACK_BARS]["close"]) - 1.0) * 10000


def _simulate(event, rows):
    index = next((i for i, row in enumerate(rows) if _bar_time(row) == event["timestamp"]), None)
    if index is None or index + MAX_HOLD_BARS >= len(rows):
        return None
    entry = float(rows[index + 1].get("open", rows[index + 1]["close"]))
    stop = entry * (1.0 + STOP_LOSS_BPS / 10000.0)
    target = entry * (1.0 + TAKE_PROFIT_BPS / 10000.0)
    exit_price = float(rows[index + MAX_HOLD_BARS]["close"])
    exit_reason = "time"
    for row in rows[index + 1:index + MAX_HOLD_BARS + 1]:
        low = float(row.get("low", row["close"]))
        high = float(row.get("high", row["close"]))
        if low <= stop:
            exit_price = stop
            exit_reason = "stop"
            break
        if high >= target:
            exit_price = target
            exit_reason = "target"
            break
    gross_bps = (exit_price / entry - 1.0) * 10000.0
    net_bps = gross_bps - 2.0 * (FEE_BPS_PER_SIDE + SLIPPAGE_BPS_PER_SIDE)
    return {"coin": event["coin"], "timestamp": event["timestamp"], "entry": entry,
            "exit": exit_price, "gross_bps": gross_bps, "net_bps": net_bps,
            "exit_reason": exit_reason}


def _stats(trades):
    values = [trade["net_bps"] for trade in trades]
    if not values:
        return {"trades": 0, "win_rate": None, "expectancy_bps": None, "profit_factor": None,
                "max_drawdown_bps": None}
    equity = 0.0
    peak = 0.0
    max_dd = 0.0
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value <= 0]
    for value in values:
        equity += value
        peak = max(peak, equity)
        max_dd = min(max_dd, equity - peak)
    profit_factor = sum(wins) / abs(sum(losses)) if losses and sum(losses) else None
    return {"trades": len(values), "win_rate": len(wins) / len(values),
            "expectancy_bps": sum(values) / len(values), "profit_factor": profit_factor,
            "max_drawdown_bps": max_dd}


def run(price_map, derivatives_map, *, start_ms=None, end_ms=None):
    rows_by_coin = _price_rows(price_map)
    all_events = []
    raw = _frozen_long_events(price_map, derivatives_map)
    for event in raw:
        if start_ms is not None and event["timestamp"] < start_ms:
            continue
        if end_ms is not None and event["timestamp"] > end_ms:
            continue
        event = dict(event)
        event["btc_trend_4h_bps"] = _btc_trend_bps(event["timestamp"], rows_by_coin.get("BTC", []))
        all_events.append(event)
    events = _dedup(all_events)
    selected = [event for event in events if event["btc_trend_4h_bps"] is not None
                and event["btc_trend_4h_bps"] > BTC_UPTREND_MIN_BPS
                and event["oi_change_pct"] <= OI_DROP_MAX_PCT
                and event["event_return_bps"] <= EVENT_DROP_MAX_BPS]
    trades = [trade for event in selected if (trade := _simulate(event, rows_by_coin[event["coin"]])) is not None]
    by_coin = {coin: _stats([trade for trade in trades if trade["coin"] == coin])
               for coin in sorted({trade["coin"] for trade in trades})}
    return {"research_id": "long_unwind_filter_research_v1", "decision": "HOLD",
            "parameters": {"btc_trend": "BTC 4h close return > 0 bps", "oi_drop": "OI change <= -6%",
                            "event_drop": "event 15m return <= -150 bps", "entry": "next 15m open",
                            "stop_loss_bps": STOP_LOSS_BPS, "take_profit_bps": TAKE_PROFIT_BPS,
                            "max_hold_bars": MAX_HOLD_BARS, "fee_bps_per_side": FEE_BPS_PER_SIDE,
                            "slippage_bps_per_side": SLIPPAGE_BPS_PER_SIDE},
            "counts": {"base_events": len(events), "selected_events": len(selected), "trades": len(trades)},
            "overall": _stats(trades), "by_coin": by_coin,
            "event_years": dict(Counter(datetime.fromtimestamp(e["timestamp"] / 1000, timezone.utc).year for e in events)),
            "trades": trades}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-path", required=True)
    parser.add_argument("--derivatives-path", required=True)
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    price_map = json.loads(Path(args.price_path).read_text(encoding="utf-8"))
    derivatives_map = json.loads(Path(args.derivatives_path).read_text(encoding="utf-8"))
    start_ms = int(datetime.fromisoformat(args.start).astimezone(timezone.utc).timestamp() * 1000) if args.start else None
    end_ms = int(datetime.fromisoformat(args.end).astimezone(timezone.utc).timestamp() * 1000) if args.end else None
    report = run(price_map, derivatives_map, start_ms=start_ms, end_ms=end_ms)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("research_id", "counts", "overall", "by_coin")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

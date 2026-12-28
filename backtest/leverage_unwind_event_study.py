"""Research-only leverage-unwind proxy event study using OI + price + volume."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median


BAR_MS = 15 * 60 * 1000
DAY_MS = 24 * 60 * 60 * 1000
HORIZONS = ("5m", "15m", "30m", "1h")
HORIZON_BARS = {"5m": None, "15m": 1, "30m": 2, "1h": 4}
OI_LOOKBACK_DAYS = 30
VOLUME_LOOKBACK_BARS = 30 * 24 * 4


def _float(value):
    try:
        result = float(value)
        return result if result == result and abs(result) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _percentile(values, q):
    values = sorted(float(value) for value in values if value is not None)
    if not values:
        return None
    position = (len(values) - 1) * q
    lower = int(position)
    upper = min(lower + 1, len(values) - 1)
    return values[lower] + (values[upper] - values[lower]) * (position - lower)


def _timestamp(row):
    value = row.get("open_time", row.get("time", row.get("timestamp")))
    if isinstance(value, (int, float)):
        return int(value)
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def load_inputs(price_path, derivatives_path):
    prices = json.loads(Path(price_path).read_text(encoding="utf-8"))
    derivatives = json.loads(Path(derivatives_path).read_text(encoding="utf-8"))
    return prices, derivatives


def _summary(rows, field):
    values = [row[field] for row in rows if row.get(field) is not None]
    return {
        "count": len(values),
        "mean_bps": mean(values) if values else None,
        "median_bps": median(values) if values else None,
        "p10_bps": _percentile(values, 0.10),
        "p90_bps": _percentile(values, 0.90),
        "positive_rate": sum(value > 0 for value in values) / len(values) if values else None,
    }


def classify_recovery(previous_close, event_close, target_close):
    """Frozen 1h path classification; does not change event detection."""
    if target_close is None:
        return "unavailable"
    if target_close >= previous_close:
        return "Full Recovery"
    if target_close > event_close:
        return "Partial Recovery"
    return "Continued Decline"


def run_event_study(price_map, derivatives_map, *, cooldown_bars=4):
    events = []
    baselines = []
    usable_coins = []
    for coin, raw_bars in price_map.items():
        oi_rows = sorted(
            ((int(row["time"]), _float(row.get("open_interest"))) for row in derivatives_map.get(coin, [])),
            key=lambda item: item[0],
        )
        oi_rows = [(timestamp, value) for timestamp, value in oi_rows if value is not None and value > 0]
        if len(oi_rows) < OI_LOOKBACK_DAYS + 1:
            continue
        bars = []
        for raw in raw_bars:
            timestamp = _timestamp(raw)
            close = _float(raw.get("close"))
            volume = _float(raw.get("quote_volume"))
            if volume is None:
                volume = (close or 0.0) * (_float(raw.get("volume")) or 0.0)
            if timestamp is not None and close and volume and volume > 0:
                bars.append({"timestamp": timestamp, "close": close, "volume": volume})
        bars.sort(key=lambda row: row["timestamp"])
        if len(bars) <= VOLUME_LOOKBACK_BARS + 4:
            continue
        usable_coins.append(coin)
        oi_index = {timestamp: value for timestamp, value in oi_rows}
        daily_changes = []
        daily_change_by_day = {}
        for index in range(1, len(oi_rows)):
            timestamp, current = oi_rows[index]
            previous = oi_rows[index - 1][1]
            change = current / previous - 1.0 if previous else None
            if change is not None:
                daily_changes.append(change)
                daily_change_by_day[timestamp // DAY_MS] = change
        last_event_index = -cooldown_bars
        by_timestamp = {row["timestamp"]: row for row in bars}
        for index in range(1, len(bars)):
            bar = bars[index]
            day = bar["timestamp"] // DAY_MS
            oi_timestamp = max((timestamp for timestamp in oi_index if timestamp <= bar["timestamp"]), default=None)
            if oi_timestamp is None or oi_timestamp // DAY_MS not in daily_change_by_day:
                continue
            prior_changes = [value for timestamp, value in daily_change_by_day.items() if timestamp < oi_timestamp // DAY_MS][-OI_LOOKBACK_DAYS:]
            prior_volumes = [row["volume"] for row in bars[max(0, index - VOLUME_LOOKBACK_BARS):index]]
            if len(prior_changes) < OI_LOOKBACK_DAYS or len(prior_volumes) < VOLUME_LOOKBACK_BARS:
                continue
            oi_change = daily_change_by_day[oi_timestamp // DAY_MS]
            oi_threshold = _percentile(prior_changes, 0.10)
            volume_threshold = _percentile(prior_volumes, 0.99)
            price_return = bar["close"] / bars[index - 1]["close"] - 1.0
            if oi_change >= oi_threshold or bar["volume"] <= volume_threshold or price_return == 0:
                continue
            direction = "long_unwind" if price_return < 0 else "short_unwind"
            if index - last_event_index < cooldown_bars:
                continue
            last_event_index = index
            event = {"coin": coin, "timestamp": bar["timestamp"], "index": index, "year": datetime.fromtimestamp(bar["timestamp"] / 1000, timezone.utc).year,
                     "direction": direction, "oi_change_pct": oi_change * 100.0, "oi_threshold_pct": oi_threshold * 100.0,
                     "volume": bar["volume"], "volume_threshold": volume_threshold, "event_return_bps": price_return * 10000}
            event["outcomes"] = {}
            for horizon, offset in HORIZON_BARS.items():
                target = by_timestamp.get(bar["timestamp"] + offset * BAR_MS) if offset else None
                raw = ((target["close"] / bar["close"] - 1.0) * 10000) if target else None
                reversion_sign = 1 if direction == "long_unwind" else -1
                event["outcomes"][horizon] = {"raw_return_bps": raw, "reversion_return_bps": raw * reversion_sign if raw is not None else None,
                                               "available": raw is not None}
            event["recovery_classification"] = classify_recovery(
                bars[index - 1]["close"],
                bar["close"],
                by_timestamp.get(bar["timestamp"] + 4 * BAR_MS, {}).get("close"),
            )
            events.append(event)
        # Matched baseline: high-volume bars with the same price direction but no OI unwind.
        for index in range(VOLUME_LOOKBACK_BARS, len(bars) - 4):
            bar = bars[index]
            prior_volumes = [row["volume"] for row in bars[index - VOLUME_LOOKBACK_BARS:index]]
            if bar["volume"] <= (_percentile(prior_volumes, 0.99) or 0):
                continue
            price_return = bar["close"] / bars[index - 1]["close"] - 1.0
            if price_return == 0:
                continue
            direction = "long_unwind" if price_return < 0 else "short_unwind"
            baselines.append({"direction": direction, **{h: ((bars[index + offset]["close"] / bar["close"] - 1.0) * 10000) * (1 if direction == "long_unwind" else -1) for h, offset in HORIZON_BARS.items() if offset}})
    by_direction = {}
    for direction in ("long_unwind", "short_unwind"):
        selected = [event for event in events if event["direction"] == direction]
        by_direction[direction] = {horizon: _summary([{**event["outcomes"][horizon], "reversion_bps": event["outcomes"][horizon]["reversion_return_bps"]} for event in selected], "reversion_bps") for horizon in HORIZONS}
    baseline_summary = {horizon: _summary([{ "value": row[horizon]} for row in baselines if horizon in row], "value") for horizon in HORIZONS}
    return {"research_id": "leverage_unwind_proxy_v1", "decision": "HOLD", "proxy_warning": "OI + volume + price cannot identify forced liquidations; no liquidation feed was used.",
            "parameters": {"oi_frequency": "daily", "price_frequency": "15m", "oi_lookback_days": OI_LOOKBACK_DAYS, "oi_threshold": "prior 30 daily OI changes 10th percentile", "volume_threshold": "prior 30 days of 15m bars 99th percentile", "cooldown": "1h", "horizons": list(HORIZONS)},
            "coverage": {"coins": sorted(usable_coins), "events": len(events), "years": sorted({event["year"] for event in events}), "input_price_bars": sum(len(value) for value in price_map.values())},
            "recovery_classification": {name: sum(event["recovery_classification"] == name for event in events) for name in ("Full Recovery", "Partial Recovery", "Continued Decline", "unavailable")},
            "by_direction": by_direction, "matched_high_volume_baseline": baseline_summary, "events": events}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-path", required=True)
    parser.add_argument("--derivatives-path", required=True)
    parser.add_argument("--output", default="data/research_artifacts/leverage_unwind_proxy_v1.json")
    args = parser.parse_args(argv)
    price_map, derivatives_map = load_inputs(args.price_path, args.derivatives_path)
    report = run_event_study(price_map, derivatives_map)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("research_id", "decision", "coverage", "by_direction", "matched_high_volume_baseline")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

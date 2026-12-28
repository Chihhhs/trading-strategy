"""Matched-control study for the frozen Long Unwind proxy, research only."""

from __future__ import annotations

import argparse
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median

try:
    from backtest.leverage_unwind_event_study import (
        BAR_MS,
        DAY_MS,
        HORIZON_BARS,
        OI_LOOKBACK_DAYS,
        VOLUME_LOOKBACK_BARS,
        _percentile,
        load_inputs,
        run_event_study,
    )
except ModuleNotFoundError:
    from leverage_unwind_event_study import (
        BAR_MS,
        DAY_MS,
        HORIZON_BARS,
        OI_LOOKBACK_DAYS,
        VOLUME_LOOKBACK_BARS,
        _percentile,
        load_inputs,
        run_event_study,
    )


MATCH_RETURN_REL = 0.25
MATCH_RETURN_ABS_BPS = 50.0
MATCH_VOLUME_PCT_POINTS = 0.5
MATCH_PRETREND_BPS = 100.0
BOOTSTRAP_RUNS = 20_000
HORIZONS = ("15m", "30m", "1h", "4h")


def _day(timestamp):
    return datetime.fromtimestamp(timestamp / 1000, timezone.utc).date().isoformat()


def _event_features(coin, event, bars):
    index = event["index"]
    previous_close = bars[index - 1]["close"]
    event_close = bars[index]["close"]
    future = bars[index + 1:index + 17]
    return {
        "coin": coin,
        "timestamp": event["timestamp"],
        "index": index,
        "event_return_bps": (event_close / previous_close - 1.0) * 10000,
        "volume_percentile": event["volume_percentile"],
        "pretrend_4h_bps": (previous_close / bars[index - 17]["close"] - 1.0) * 10000,
        "oi_change_pct": event["oi_change_pct"],
        "outcomes": {
            horizon: ((bars[index + offset]["close"] / event_close - 1.0) * 10000)
            for horizon, offset in {**HORIZON_BARS, "4h": 16}.items()
            if offset and index + offset < len(bars)
        },
        "recovery_4h": any(bar["close"] >= previous_close for bar in future),
        "mfe_bps": max((bar["close"] / event_close - 1.0) * 10000 for bar in future) if future else None,
        "mae_bps": min((bar["close"] / event_close - 1.0) * 10000 for bar in future) if future else None,
    }


def _candidate_rows(price_map, derivatives_map):
    """Build frozen event candidates without changing the production detector."""
    production = run_event_study(price_map, derivatives_map)
    by_coin = {coin: list(bars) for coin, bars in price_map.items()}
    candidates = []
    for coin, rows in by_coin.items():
        oi_rows = sorted((int(row["time"]), float(row["open_interest"])) for row in derivatives_map.get(coin, []) if row.get("open_interest") is not None)
        if len(oi_rows) < OI_LOOKBACK_DAYS + 1:
            continue
        oi_by_day = {timestamp // DAY_MS: value for timestamp, value in oi_rows}
        changes = {}
        for index in range(1, len(oi_rows)):
            changes[oi_rows[index][0] // DAY_MS] = oi_rows[index][1] / oi_rows[index - 1][1] - 1.0
        for index in range(VOLUME_LOOKBACK_BARS, len(rows) - 16):
            timestamp = int(rows[index].get("open_time", rows[index].get("time")))
            day = timestamp // DAY_MS
            oi_days = [key for key in oi_by_day if key <= day]
            if not oi_days or oi_days[-1] not in changes:
                continue
            prior_oi_changes = [value for key, value in changes.items() if key < oi_days[-1]][-OI_LOOKBACK_DAYS:]
            prior_volumes = [float(row.get("quote_volume") or row["close"] * row["volume"]) for row in rows[index - VOLUME_LOOKBACK_BARS:index]]
            volume = float(rows[index].get("quote_volume") or rows[index]["close"] * rows[index]["volume"])
            oi_change = changes[oi_days[-1]]
            oi_threshold = _percentile(prior_oi_changes, 0.10) if len(prior_oi_changes) >= OI_LOOKBACK_DAYS else None
            volume_threshold = _percentile(prior_volumes, 0.99)
            if oi_threshold is None or volume <= volume_threshold:
                continue
            previous_close = rows[index - 1]["close"]
            event_return = (rows[index]["close"] / previous_close - 1.0) * 10000
            if event_return >= 0:
                continue
            volume_percentile = 100.0 * sum(value <= volume for value in prior_volumes) / len(prior_volumes)
            candidates.append({"coin": coin, "timestamp": timestamp, "index": index, "event_return_bps": event_return,
                               "volume_percentile": volume_percentile, "pretrend_4h_bps": (previous_close / rows[index - 17]["close"] - 1.0) * 10000,
                               "oi_change_pct": oi_change * 100.0, "oi_threshold_pct": oi_threshold * 100.0,
                               "is_long_unwind": oi_change < oi_threshold})
    return candidates


def _dedup(rows):
    by_day = {}
    for row in rows:
        by_day.setdefault((row["coin"], _day(row["timestamp"])), []).append(row)
    representatives = [max(group, key=lambda row: abs(row["event_return_bps"])) for group in by_day.values()]
    result = []
    for coin in sorted({row["coin"] for row in representatives}):
        last = -10**30
        for row in sorted((item for item in representatives if item["coin"] == coin), key=lambda item: item["timestamp"]):
            if row["timestamp"] - last > 24 * 60 * 60 * 1000:
                result.append(row)
                last = row["timestamp"]
    return result


def _attach_outcomes(rows, price_map):
    result = []
    for row in rows:
        bars = price_map[row["coin"]]
        enriched = dict(row)
        enriched.update(_event_features(row["coin"], row, bars))
        result.append(enriched)
    return result


def _matches(event, control):
    if event["coin"] != control["coin"] or _day(event["timestamp"]) == _day(control["timestamp"]):
        return False
    return (
        abs(event["event_return_bps"] - control["event_return_bps"]) <= max(MATCH_RETURN_ABS_BPS, abs(event["event_return_bps"]) * MATCH_RETURN_REL)
        and abs(event["volume_percentile"] - control["volume_percentile"]) <= MATCH_VOLUME_PCT_POINTS
        and abs(event["pretrend_4h_bps"] - control["pretrend_4h_bps"]) <= MATCH_PRETREND_BPS
    )


def match_events(events, controls):
    used = set()
    pairs = []
    for event in sorted(events, key=lambda row: row["timestamp"]):
        eligible = [control for control in controls if control["timestamp"] not in used and _matches(event, control)]
        if not eligible:
            continue
        control = min(eligible, key=lambda row: (
            abs(event["event_return_bps"] - row["event_return_bps"]),
            abs(event["volume_percentile"] - row["volume_percentile"]),
            abs(event["pretrend_4h_bps"] - row["pretrend_4h_bps"]),
        ))
        used.add(control["timestamp"])
        pairs.append({"event": event, "control": control})
    return pairs


def _bootstrap(pairs, field, *, seed=42):
    if field in HORIZONS:
        values = lambda pair: (pair["event"]["outcomes"].get(field), pair["control"]["outcomes"].get(field))
    else:
        values = lambda pair: (pair["event"].get(field), pair["control"].get(field))
    differences = [event_value - control_value for pair in pairs for event_value, control_value in [values(pair)] if event_value is not None and control_value is not None]
    if not differences:
        return {"count": 0, "mean_difference": None, "ci95": [None, None], "probability_event_outperforms": None}
    rng = random.Random(seed)
    samples = sorted(mean(rng.choices(differences, k=len(differences))) for _ in range(BOOTSTRAP_RUNS))
    return {"count": len(differences), "mean_difference": mean(differences), "ci95": [samples[int(0.025 * len(samples))], samples[int(0.975 * len(samples))]],
            "probability_event_outperforms": sum(value > 0 for value in samples) / len(samples)}


def summarize(pairs):
    return {field: _bootstrap(pairs, field) for field in ("15m", "30m", "1h", "4h", "mfe_bps", "mae_bps", "recovery_4h")}


def run(price_map, derivatives_map, *, oos_start_ms=None):
    production_events = _candidate_rows(price_map, derivatives_map)
    long_events = [row for row in production_events if row["is_long_unwind"]]
    controls = [row for row in production_events if not row["is_long_unwind"]]
    if oos_start_ms is not None:
        long_events = [row for row in long_events if row["timestamp"] >= int(oos_start_ms)]
        controls = [row for row in controls if row["timestamp"] >= int(oos_start_ms)]
    long_events = _attach_outcomes(_dedup(long_events), price_map)
    controls = _attach_outcomes(_dedup(controls), price_map)
    pairs = match_events(long_events, controls)
    by_coin = {coin: summarize([pair for pair in pairs if pair["event"]["coin"] == coin]) for coin in sorted({pair["event"]["coin"] for pair in pairs})}
    leave_one = {coin: summarize([pair for pair in pairs if pair["event"]["coin"] != coin]) for coin in sorted({pair["event"]["coin"] for pair in pairs})}
    return {"research_id": "matched_long_unwind_control_v1", "decision": "HOLD", "parameters": {"deduplication": "Coin+Date then earliest per Coin with 24h cooldown", "matching": {"return_relative": MATCH_RETURN_REL, "return_abs_bps": MATCH_RETURN_ABS_BPS, "volume_percentile_points": MATCH_VOLUME_PCT_POINTS, "pretrend_bps": MATCH_PRETREND_BPS}, "bootstrap_runs": BOOTSTRAP_RUNS},
            "counts": {"long_unwind_candidates": len(long_events), "control_candidates": len(controls), "matched_pairs": len(pairs)}, "overall": summarize(pairs), "by_coin": by_coin, "leave_one_coin_out": leave_one, "pairs": pairs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--price-path", required=True)
    parser.add_argument("--derivatives-path", required=True)
    parser.add_argument("--output", default="data/research_artifacts/matched_long_unwind_control_v1.json")
    parser.add_argument("--oos-start", default=None, help="UTC ISO timestamp; filter events after this timestamp")
    args = parser.parse_args(argv)
    prices, derivatives = load_inputs(args.price_path, args.derivatives_path)
    oos_start_ms = int(datetime.fromisoformat(args.oos_start).astimezone(timezone.utc).timestamp() * 1000) if args.oos_start else None
    report = run(prices, derivatives, oos_start_ms=oos_start_ms)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("research_id", "decision", "counts", "overall")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

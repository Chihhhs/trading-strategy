"""Research-only attribution of the S/R retest edge lost by Fib filtering."""

from __future__ import annotations

import argparse
import json
import math
import statistics
from datetime import datetime, timezone
from collections import defaultdict
from pathlib import Path
from typing import Any

from trading_strategy.backtest.sr_flip_fib import SRFlipFibConfig, _pivot_at, detect_events, normalize_bars


GROUPS = {
    "retest_all": lambda event: event.get("retest_index") is not None,
    "retest_and_fib": lambda event: event.get("retest_index") is not None and event.get("confluence_index") is not None,
    "retest_rejected_by_fib": lambda event: event.get("retest_index") is not None and event.get("confluence_index") is None,
}
HORIZON = 24
FEE_BPS = 4.5
SLIPPAGE_BPS = 2.0


def _signed(direction: str, value: float) -> float:
    return value if direction == "long" else -value


def _stop_for_entry(event: dict[str, Any], bars: list[dict[str, Any]], entry_index: int, config: SRFlipFibConfig) -> float:
    direction = event["direction"]
    anchor = event["fib_anchors"]
    if direction == "long":
        anchor_index = int(anchor["low_index"])
        stop_pivot = float(anchor["low"])
        kind = "low"
    else:
        anchor_index = int(anchor["high_index"])
        stop_pivot = float(anchor["high"])
        kind = "high"
    for confirmed_index in range(anchor_index + 1, entry_index + 1):
        pivot_index = confirmed_index - config.pivot_length
        if _pivot_at(bars, pivot_index, config.pivot_length, kind):
            value = float(bars[pivot_index][kind])
            stop_pivot = min(stop_pivot, value) if direction == "long" else max(stop_pivot, value)
    atr = float(event.get("atr") or 0.0)
    return stop_pivot - atr * config.stop_buffer_atr if direction == "long" else stop_pivot + atr * config.stop_buffer_atr


def retracement_depth(event: dict[str, Any], bars: list[dict[str, Any]], retest_index: int) -> float | None:
    """Return signed-direction retracement depth from the breakout swing."""
    anchor = event["fib_anchors"]
    direction = event["direction"]
    if direction == "long":
        low = float(anchor["low"])
        high = float(anchor["high"])
        span = high - low
        return (high - float(bars[retest_index]["low"])) / span if span > 0 else None
    low = float(anchor["low"])
    high = float(anchor["high"])
    span = high - low
    return (float(bars[retest_index]["high"]) - low) / span if span > 0 else None


def _execute(event: dict[str, Any], bars: list[dict[str, Any]], signal_index: int, config: SRFlipFibConfig, stop_override: float | None = None) -> dict[str, Any] | None:
    if signal_index + 1 >= len(bars):
        return None
    direction = event["direction"]
    cost = (FEE_BPS + SLIPPAGE_BPS) / 10_000.0
    raw_entry = float(bars[signal_index + 1]["open"])
    entry = raw_entry * (1 + cost if direction == "long" else 1 - cost)
    stop = float(stop_override) if stop_override is not None else _stop_for_entry(event, bars, signal_index, config)
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    one_r = entry + risk if direction == "long" else entry - risk
    two_r = entry + 2 * risk if direction == "long" else entry - 2 * risk
    target = entry + config.take_profit_rr * risk if direction == "long" else entry - config.take_profit_rr * risk
    exit_price = float(bars[-1]["close"])
    exit_reason = "eod"
    exit_index = len(bars) - 1
    hit_1r = hit_2r = False
    mfe_price = entry
    mae_price = entry
    for index in range(signal_index + 1, len(bars)):
        bar = bars[index]
        high = float(bar["high"])
        low = float(bar["low"])
        mfe_price = max(mfe_price, high) if direction == "long" else min(mfe_price, low)
        mae_price = min(mae_price, low) if direction == "long" else max(mae_price, high)
        if direction == "long":
            hit_1r = hit_1r or high >= one_r
            hit_2r = hit_2r or high >= two_r
            if float(bar["open"]) <= stop:
                exit_price, exit_reason, exit_index = float(bar["open"]), "stop_gap", index
                break
            if low <= stop:
                exit_price, exit_reason, exit_index = stop, "stop", index
                break
            if high >= target:
                exit_price, exit_reason, exit_index = target, "target", index
                break
        else:
            hit_1r = hit_1r or low <= one_r
            hit_2r = hit_2r or low <= two_r
            if float(bar["open"]) >= stop:
                exit_price, exit_reason, exit_index = float(bar["open"]), "stop_gap", index
                break
            if high >= stop:
                exit_price, exit_reason, exit_index = stop, "stop", index
                break
            if low <= target:
                exit_price, exit_reason, exit_index = target, "target", index
                break
    exit_fill = exit_price * (1 - cost if direction == "long" else 1 + cost)
    signed_return = _signed(direction, exit_fill / entry - 1.0)
    return {
        "symbol": event["symbol"],
        "direction": direction,
        "regime": event["regime"],
        "volatility_bucket": event["volatility_bucket"],
        "signal_index": signal_index,
        "entry_index": signal_index + 1,
        "exit_index": exit_index,
        "entry": entry,
        "stop": stop,
        "risk_pct": risk / entry,
        "r": signed_return / (risk / entry),
        "mfe_r": _signed(direction, mfe_price / entry - 1.0) / (risk / entry),
        "mae_r": _signed(direction, mae_price / entry - 1.0) / (risk / entry),
        "hit_1r": hit_1r,
        "hit_2r": hit_2r,
        "exit_reason": exit_reason,
        "entry_delay_from_breakout": signal_index - int(event["breakout_index"]),
    }


def _summary(trades: list[dict[str, Any]]) -> dict[str, Any]:
    values = [float(row["r"]) for row in trades]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    return {
        "trade_count": len(values),
        "net_r": sum(values),
        "positive_r": sum(value for value in values if value > 0),
        "negative_r": sum(value for value in values if value < 0),
        "expectancy_r": statistics.fmean(values) if values else None,
        "median_r": statistics.median(values) if values else None,
        "win_rate": len(wins) / len(values) if values else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses else None,
        "mfe_r": statistics.fmean(row["mfe_r"] for row in trades) if trades else None,
        "mae_r": statistics.fmean(row["mae_r"] for row in trades) if trades else None,
        "one_r_hit_rate": sum(row["hit_1r"] for row in trades) / len(trades) if trades else None,
        "two_r_hit_rate": sum(row["hit_2r"] for row in trades) / len(trades) if trades else None,
        "mean_entry_delay_bars": statistics.fmean(row["entry_delay_from_breakout"] for row in trades) if trades else None,
        "mean_risk_pct": statistics.fmean(row["risk_pct"] for row in trades) if trades else None,
    }


def _grouped_summary(trades: list[dict[str, Any]], field: str) -> dict[str, Any]:
    buckets = defaultdict(list)
    for trade in trades:
        buckets[str(trade[field])].append(trade)
    return {key: _summary(value) for key, value in sorted(buckets.items())}


def _depth_bucket(depth: float | None) -> str:
    if depth is None:
        return "unknown"
    if depth <= 0.382:
        return "<=0.382"
    if depth <= 0.5:
        return "0.382-0.500"
    if depth <= 0.618:
        return "0.500-0.618"
    if depth <= 0.786:
        return "0.618-0.786"
    return ">0.786"


def _correlation(trades: list[dict[str, Any]], x_field: str, y_field: str) -> float | None:
    pairs = [(float(row[x_field]), float(row[y_field])) for row in trades if row.get(x_field) is not None and row.get(y_field) is not None]
    if len(pairs) < 3:
        return None
    xs, ys = zip(*pairs)
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in pairs)
    denominator = math.sqrt(sum((x - mean_x) ** 2 for x in xs) * sum((y - mean_y) ** 2 for y in ys))
    return numerator / denominator if denominator else None


def _depth_distribution(trades: list[dict[str, Any]]) -> dict[str, Any]:
    values = sorted(float(row["retracement_depth"]) for row in trades if row.get("retracement_depth") is not None)
    if not values:
        return {"count": 0}
    pick = lambda fraction: values[min(len(values) - 1, int((len(values) - 1) * fraction))]
    return {"count": len(values), "min": values[0], "p10": pick(0.10), "p25": pick(0.25), "median": pick(0.50), "p75": pick(0.75), "p90": pick(0.90), "max": values[-1], "mean": statistics.fmean(values)}


def _run_group(events: list[dict[str, Any]], bars_by_symbol: dict[str, list[dict[str, Any]]], group: str, entry_mode: str, config: SRFlipFibConfig) -> dict[str, Any]:
    selected = [event for event in events if event["split"] == "final_oos" and GROUPS[group](event)]
    active_until = {}
    trades = []
    for event in sorted(selected, key=lambda row: (row["symbol"], row["retest_index"] or 0)):
        if entry_mode == "retest_entry" or group != "retest_and_fib":
            signal_index = int(event["retest_index"])
        else:
            signal_index = int(event["confluence_index"])
        if active_until.get(event["symbol"], -1) >= signal_index:
            continue
        stop_override = float(event["stop"]) if entry_mode == "existing_model" else None
        trade = _execute(event, bars_by_symbol[event["symbol"]], signal_index, config, stop_override=stop_override)
        if trade:
            active_until[event["symbol"]] = trade["exit_index"]
            depth = retracement_depth(event, bars_by_symbol[event["symbol"]], int(event["retest_index"]))
            trade["retracement_depth"] = depth
            trade["depth_bucket"] = _depth_bucket(depth)
            trade["period"] = datetime.fromtimestamp(float(bars_by_symbol[event["symbol"]][int(event["retest_index"])]["time"]) / 1000.0, tz=timezone.utc).strftime("%Y-%m")
            trades.append(trade)
    result = _summary(trades)
    result.update({
        "long": _summary([row for row in trades if row["direction"] == "long"]),
        "short": _summary([row for row in trades if row["direction"] == "short"]),
        "by_symbol": _grouped_summary(trades, "symbol"),
        "by_period": _grouped_summary(trades, "period"),
        "by_regime": _grouped_summary(trades, "regime"),
        "by_depth_bucket": _grouped_summary(trades, "depth_bucket"),
        "depth_distribution": _depth_distribution(trades),
        "depth_correlation": {
            "expectancy_r": _correlation(trades, "retracement_depth", "r"),
            "mfe_r": _correlation(trades, "retracement_depth", "mfe_r"),
            "mae_r": _correlation(trades, "retracement_depth", "mae_r"),
        },
        "concentration": _concentration(trades),
        "trades": trades,
    })
    return result


def _concentration(trades: list[dict[str, Any]]) -> dict[str, Any]:
    by_symbol = defaultdict(float)
    by_period = defaultdict(float)
    for trade in trades:
        by_symbol[trade["symbol"]] += float(trade["r"])
        by_period[trade["period"]] += float(trade["r"])
    positive_symbol_total = sum(value for value in by_symbol.values() if value > 0)
    positive_period_total = sum(value for value in by_period.values() if value > 0)
    top_symbol = max(by_symbol.items(), key=lambda item: item[1], default=(None, 0.0))
    top_period = max(by_period.items(), key=lambda item: item[1], default=(None, 0.0))
    return {
        "top_symbol": top_symbol[0],
        "top_symbol_net_r": top_symbol[1],
        "top_symbol_share_of_positive_r": top_symbol[1] / positive_symbol_total if positive_symbol_total > 0 else None,
        "top_period": top_period[0],
        "top_period_net_r": top_period[1],
        "top_period_share_of_positive_r": top_period[1] / positive_period_total if positive_period_total > 0 else None,
    }


def build_report(data: dict[str, list[dict[str, Any]]], config: SRFlipFibConfig | None = None) -> dict[str, Any]:
    config = config or SRFlipFibConfig()
    bars_by_symbol = {symbol: normalize_bars(bars) for symbol, bars in data.items()}
    events = [event for symbol, bars in sorted(data.items()) for event in detect_events(symbol, bars, config)]
    result = {
        "research_only": True,
        "execution_authorized": False,
        "parameters": {"fixed": True, "config": config.__dict__},
        "execution_model": {"fee_bps": FEE_BPS, "slippage_bps": SLIPPAGE_BPS, "signal_delay": "next_bar_open", "stop_gap": "next_bar_open", "same_bar_priority": "stop_first", "split": "final_oos_only"},
        "event_counts_all": {group: sum(GROUPS[group](event) for event in events) for group in GROUPS},
        "event_counts_oos": {group: sum(event["split"] == "final_oos" and GROUPS[group](event) for event in events) for group in GROUPS},
        "groups": {group: _run_group(events, bars_by_symbol, group, "retest_entry", config) for group in GROUPS},
        "groups_existing_execution_model": {
            group: _run_group(events, bars_by_symbol, group, "existing_model", config)
            for group in GROUPS
        },
        "decision": "INCONCLUSIVE_DUE_TO_SAMPLE_OR_CONCENTRATION",
    }
    return result


def render_summary(report: dict[str, Any]) -> str:
    lines = ["# S/R Retest vs Fib Attribution (OOS only)", "", "Research-only; no paper/live/execution authorization.", ""]
    for group, result in report["groups"].items():
        lines.append(f"## {group}")
        lines.append(f"- trades: {result['trade_count']}")
        lines.append(f"- net R: {result['net_r']} (positive R {result['positive_r']}, negative R {result['negative_r']})")
        lines.append(f"- expectancy R: {result['expectancy_r']}")
        lines.append(f"- median R: {result['median_r']}")
        lines.append(f"- win rate: {result['win_rate']}")
        lines.append(f"- profit factor: {result['profit_factor']}")
        lines.append(f"- MFE/MAE R: {result['mfe_r']} / {result['mae_r']}")
        lines.append(f"- 1R/2R hit rate: {result['one_r_hit_rate']} / {result['two_r_hit_rate']}")
        lines.append(f"- mean entry delay / risk: {result['mean_entry_delay_bars']} bars / {result['mean_risk_pct']}")
        lines.append(f"- depth correlation (R/MFE/MAE): {result['depth_correlation']}")
        lines.append(f"- continuous depth distribution: {result['depth_distribution']}")
        lines.append(f"- concentration: {result['concentration']}")
        lines.append("")
    diagnostic = report["groups_existing_execution_model"]["retest_and_fib"]
    lines.extend(["## Existing execution model: retest_and_fib", f"- trades: {diagnostic['trade_count']}", f"- expectancy R: {diagnostic['expectancy_r']}", f"- mean entry delay / risk: {diagnostic['mean_entry_delay_bars']} bars / {diagnostic['mean_risk_pct']}", ""])
    lines.append(f"Decision: `{report['decision']}`")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--summary-output", required=True)
    args = parser.parse_args(argv)
    data = json.loads(Path(args.data_path).read_text(encoding="utf-8"))
    report = build_report(data)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    Path(args.summary_output).write_text(render_summary(report), encoding="utf-8")
    print(json.dumps({"decision": report["decision"], "event_counts_oos": report["event_counts_oos"], "groups": {key: value["trade_count"] for key, value in report["groups"].items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

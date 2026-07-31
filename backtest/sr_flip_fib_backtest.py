"""Cost-aware research replay for the six predeclared S/R-Fib baselines."""

from __future__ import annotations

import argparse
import json
import statistics
import math
from pathlib import Path
from typing import Any

from trading_strategy.backtest.sr_flip_fib import SRFlipFibConfig, detect_events, normalize_bars


VARIANTS = {
    "breakout_immediate": "breakout_index",
    "breakout_any_retest": "any_retest_index",
    "breakout_fib_pullback": "fib_index",
    "sr_flip_retest": "retest_index",
    "sr_flip_fib": "confluence_index",
    "sr_flip_fib_confirmation": "confirmation_index",
}


def _trade(event: dict[str, Any], bars: list[dict[str, Any]], entry_index: int, fee_bps: float, slippage_bps: float) -> dict[str, Any] | None:
    if entry_index + 1 >= len(bars) or event["risk"] <= 0:
        return None
    direction = event["direction"]
    raw_entry = float(bars[entry_index + 1]["open"])
    cost_rate = (fee_bps + slippage_bps) / 10_000.0
    entry = raw_entry * (1 + cost_rate if direction == "long" else 1 - cost_rate)
    stop = float(event["stop"])
    risk = abs(entry - stop)
    target = entry + 2.0 * risk if direction == "long" else entry - 2.0 * risk
    exit_price = float(bars[-1]["close"])
    exit_reason = "eod"
    exit_index = len(bars) - 1
    for index in range(entry_index + 1, len(bars)):
        bar = bars[index]
        open_price = float(bar["open"])
        if direction == "long" and open_price <= stop:
            exit_price, exit_reason, exit_index = open_price, "stop_gap", index
            break
        if direction == "short" and open_price >= stop:
            exit_price, exit_reason, exit_index = open_price, "stop_gap", index
            break
        hit_stop = float(bar["low"]) <= stop if direction == "long" else float(bar["high"]) >= stop
        hit_target = float(bar["high"]) >= target if direction == "long" else float(bar["low"]) <= target
        if hit_stop:
            exit_price, exit_reason, exit_index = stop, "stop", index
            break
        if hit_target:
            exit_price, exit_reason, exit_index = target, "target", index
            break
    exit_fill = exit_price * (1 - cost_rate if direction == "long" else 1 + cost_rate)
    signed_return = (exit_fill / entry - 1.0) * (1 if direction == "long" else -1)
    r_multiple = signed_return / (risk / entry) if risk else None
    return {"symbol": event["symbol"], "direction": direction, "regime": event["regime"], "volatility_bucket": event["volatility_bucket"], "entry_index": entry_index + 1, "exit_index": exit_index, "entry": entry, "exit": exit_fill, "exit_reason": exit_reason, "r": r_multiple, "net_return": signed_return}


def run_backtest(data: dict[str, list[dict[str, Any]]], config: SRFlipFibConfig | None = None, fee_bps: float = 4.5, slippage_bps: float = 2.0) -> dict[str, Any]:
    config = config or SRFlipFibConfig()
    all_events = []
    bars_by_symbol = {symbol: normalize_bars(bars) for symbol, bars in data.items()}
    for symbol, bars in sorted(data.items()):
        all_events.extend(detect_events(symbol, bars, config))
    reports = {}
    for variant, field in VARIANTS.items():
        positions_until: dict[str, int] = {}
        trades = []
        for event in sorted(all_events, key=lambda row: (row["event_index"], row["symbol"])):
            index = event.get(field)
            if index is None:
                continue
            symbol = event["symbol"]
            entry_index = int(index)
            if positions_until.get(symbol, -1) >= entry_index:
                continue
            trade = _trade(event, bars_by_symbol[symbol], entry_index, fee_bps, slippage_bps)
            if trade:
                positions_until[symbol] = trade["exit_index"]
                trade["split"] = event["split"]
                trades.append(trade)
        rs = [float(trade["r"]) for trade in trades if trade["r"] is not None]
        wins = [value for value in rs if value > 0]
        losses = [value for value in rs if value < 0]
        gross_profit = sum(wins)
        gross_loss = abs(sum(losses))
        reports[variant] = {
            "trade_count": len(trades), "win_rate": len(wins) / len(rs) if rs else None,
            "expectancy_r": statistics.fmean(rs) if rs else None, "average_r": statistics.fmean(rs) if rs else None,
            "median_r": statistics.median(rs) if rs else None, "profit_factor": gross_profit / gross_loss if gross_loss else None,
            "long": _direction_summary(trades, "long"), "short": _direction_summary(trades, "short"),
            "by_split": {split: _direction_summary([trade for trade in trades if trade["split"] == split], None) for split in ("in_sample", "validation", "final_oos")},
            "by_regime": {bucket: _direction_summary([trade for trade in trades if trade["regime"] == bucket], None) for bucket in ("bull", "bear", "sideways", "unknown")},
            "by_symbol": {symbol: _direction_summary([trade for trade in trades if trade["symbol"] == symbol], None) for symbol in sorted({trade["symbol"] for trade in trades})},
            "portfolio": _portfolio_metrics(trades),
            "oos_gate": _oos_gate(trades),
            "trades": trades,
        }
    return {"research_only": True, "execution_authorized": False, "fee_bps": fee_bps, "slippage_bps": slippage_bps, "variants": reports}


def _direction_summary(trades: list[dict[str, Any]], direction: str | None) -> dict[str, Any]:
    selected = [trade for trade in trades if direction is None or trade["direction"] == direction]
    values = [float(trade["r"]) for trade in selected if trade["r"] is not None]
    return {"trades": len(values), "win_rate": sum(value > 0 for value in values) / len(values) if values else None, "average_r": statistics.fmean(values) if values else None, "median_r": statistics.median(values) if values else None}


def _portfolio_metrics(trades: list[dict[str, Any]]) -> dict[str, Any]:
    values = [float(trade["r"]) for trade in trades if trade["r"] is not None]
    equity = peak = 0.0
    drawdowns = []
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdowns.append(equity - peak)
    mean = statistics.fmean(values) if values else None
    deviation = statistics.stdev(values) if len(values) > 1 else None
    return {
        "net_r": sum(values),
        "max_drawdown_r": min(drawdowns) if drawdowns else None,
        "trade_sharpe": mean / deviation * math.sqrt(len(values)) if mean is not None and deviation else None,
        "exit_reasons": {reason: sum(trade["exit_reason"] == reason for trade in trades) for reason in sorted({trade["exit_reason"] for trade in trades})},
        "symbol_net_r": {symbol: sum(float(trade["r"]) for trade in trades if trade["symbol"] == symbol) for symbol in sorted({trade["symbol"] for trade in trades})},
    }


def _oos_gate(trades: list[dict[str, Any]]) -> dict[str, Any]:
    oos = [trade for trade in trades if trade["split"] == "final_oos"]
    values = [float(trade["r"]) for trade in oos if trade["r"] is not None]
    by_symbol = {symbol: sum(float(trade["r"]) for trade in oos if trade["symbol"] == symbol) for symbol in {trade["symbol"] for trade in oos}}
    positive = sum(value for value in values if value > 0)
    dominant = max((abs(value) for value in by_symbol.values()), default=0.0)
    total_abs = sum(abs(value) for value in by_symbol.values())
    return {
        "trade_count": len(oos),
        "expectancy_r": statistics.fmean(values) if values else None,
        "positive_after_cost": bool(values) and sum(values) > 0,
        "minimum_trade_count_pass": len(oos) >= 30,
        "single_symbol_concentration_pass": bool(total_abs == 0 or dominant / total_abs <= 0.5),
        "paper_eligible": False,
        "positive_trade_r_total": positive,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    data = json.loads(Path(args.data_path).read_text(encoding="utf-8"))
    report = run_backtest(data)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": args.output, "variants": {key: value["trade_count"] for key, value in report["variants"].items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

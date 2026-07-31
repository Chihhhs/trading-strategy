"""Cost-aware, one-factor-at-a-time S/R Flip Retest study.

The command is research-only and never writes strategy or live configuration.
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
import hashlib
import json
import math
import random
import statistics
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from trading_strategy.backtest.sr_flip_dynamic_reference import DynamicReferenceConfig, detect_events, normalize_bars


VARIANTS = ("baseline", "trend", "breakout_strength", "volatility", "breadth", "retest_quality")


def _fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_fixture(data: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    coverage = {}
    for symbol, raw in sorted(data.items()):
        bars = normalize_bars(raw)
        gaps = [b["time"] - a["time"] for a, b in zip(bars, bars[1:]) if b["time"] - a["time"] != 3_600_000]
        coverage[symbol] = {"bars": len(bars), "gaps": len(gaps), "first_time": bars[0]["time"], "last_time": bars[-1]["time"]}
    return {"symbols": len(data), "complete_schema": all(row["bars"] > 0 for row in coverage.values()), "strict_1h": all(row["gaps"] == 0 for row in coverage.values()), "coverage": coverage}


def _breadth(events: list[dict[str, Any]], bars_by_symbol: dict[str, list[dict[str, Any]]], times_by_symbol: dict[str, list[int]], event: dict[str, Any]) -> float:
    time = event["event_time"]
    aligned = total = 0
    for symbol, bars in bars_by_symbol.items():
        end = bisect_right(times_by_symbol[symbol], int(time))
        if end < 21:
            continue
        change = float(bars[end - 1]["close"]) / float(bars[end - 21]["close"]) - 1
        total += 1
        aligned += change > 0 if event["direction"] == "long" else change < 0
    return aligned / total if total else 0.0


def _passes(variant: str, event: dict[str, Any], breadth: float) -> bool:
    if variant == "baseline":
        return True
    if variant == "trend":
        return (event["direction"] == "long" and event["regime"] == "bull") or (event["direction"] == "short" and event["regime"] == "bear")
    if variant == "breakout_strength":
        return float(event["breakout_strength"] or 0) >= 1.0
    if variant == "volatility":
        return event["volatility"] == "low"
    if variant == "breadth":
        return breadth >= 0.5
    if variant == "retest_quality":
        return int(event["entry_delay"]) <= 3 and float(event["retest_depth"] or 999) <= 0.5
    raise ValueError(f"unknown variant: {variant}")


def _trade(event: dict[str, Any], bars: list[dict[str, Any]], fee_bps: float, slippage_bps: float) -> dict[str, Any] | None:
    entry_index = int(event["retest_index"]) + 1
    if entry_index >= len(bars):
        return None
    direction = event["direction"]
    cost = (fee_bps + slippage_bps) / 10_000
    raw_entry = float(bars[entry_index]["open"])
    entry = raw_entry * (1 + cost if direction == "long" else 1 - cost)
    stop = float(event["stop"])
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    target = entry + 2 * risk if direction == "long" else entry - 2 * risk
    exit_price = float(bars[-1]["close"])
    exit_index = len(bars) - 1
    reason = "eod"
    future = bars[entry_index:]
    mfe = 0.0
    mae = 0.0
    for index, bar in enumerate(future, start=entry_index):
        signed_high = (float(bar["high"]) - entry) if direction == "long" else (entry - float(bar["low"]))
        signed_low = (float(bar["low"]) - entry) if direction == "long" else (entry - float(bar["high"]))
        mfe = max(mfe, signed_high / risk)
        mae = min(mae, signed_low / risk)
        if (direction == "long" and float(bar["open"]) <= stop) or (direction == "short" and float(bar["open"]) >= stop):
            exit_price, reason, exit_index = float(bar["open"]), "stop_gap", index
            break
        hit_stop = float(bar["low"]) <= stop if direction == "long" else float(bar["high"]) >= stop
        hit_target = float(bar["high"]) >= target if direction == "long" else float(bar["low"]) <= target
        if hit_stop:
            exit_price, reason, exit_index = stop, "stop", index
            break
        if hit_target:
            exit_price, reason, exit_index = target, "target", index
            break
    exit_fill = exit_price * (1 - cost if direction == "long" else 1 + cost)
    net_return = (exit_fill / entry - 1) * (1 if direction == "long" else -1)
    return {"symbol": event["symbol"], "direction": direction, "regime": event["regime"], "event_time": event["event_time"], "entry_index": entry_index, "exit_index": exit_index, "r": net_return / (risk / entry), "net_return": net_return, "fee_drag_bps": (2 * fee_bps), "slippage_bps": (2 * slippage_bps), "mfe_r": mfe, "mae_r": mae, "exit_reason": reason}


def _summary(trades: list[dict[str, Any]], include_breakdown: bool = True) -> dict[str, Any]:
    values = [float(t["r"]) for t in trades]
    wins = [v for v in values if v > 0]
    losses = [v for v in values if v < 0]
    equity = peak = 0.0
    drawdowns = []
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdowns.append(equity - peak)
    by_symbol = {symbol: sum(float(t["r"]) for t in trades if t["symbol"] == symbol) for symbol in sorted({t["symbol"] for t in trades})}
    total_abs = sum(abs(value) for value in by_symbol.values())
    result = {
        "trade_count": len(values), "net_r": sum(values), "expectancy_r": statistics.fmean(values) if values else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses else None, "win_rate": len(wins) / len(values) if values else None,
        "max_drawdown_r": min(drawdowns) if drawdowns else None, "turnover": len(values), "fee_drag_bps": sum(t["fee_drag_bps"] for t in trades),
        "slippage_bps": sum(t["slippage_bps"] for t in trades), "mfe_r": statistics.fmean(t["mfe_r"] for t in trades) if trades else None,
        "mae_r": statistics.fmean(t["mae_r"] for t in trades) if trades else None,
        "exit_reasons": {reason: sum(t["exit_reason"] == reason for t in trades) for reason in sorted({t["exit_reason"] for t in trades})},
        "by_symbol_net_r": by_symbol, "max_symbol_abs_share": max((abs(value) / total_abs for value in by_symbol.values()), default=0.0),
    }
    if include_breakdown:
        result["by_direction"] = {
            direction: _summary([t for t in trades if t["direction"] == direction], include_breakdown=False)
            if any(t["direction"] == direction for t in trades) else {"trade_count": 0}
            for direction in ("long", "short")
        }
        result["by_regime"] = {bucket: _summary([t for t in trades if t.get("regime", "unknown") == bucket], include_breakdown=False) for bucket in sorted({t.get("regime", "unknown") for t in trades})}
        result["by_month"] = {month: _summary([t for t in trades if datetime.fromtimestamp(int(t["event_time"]) / 1000, timezone.utc).strftime("%Y-%m") == month], include_breakdown=False) for month in sorted({datetime.fromtimestamp(int(t["event_time"]) / 1000, timezone.utc).strftime("%Y-%m") for t in trades})}
    return result


def _bootstrap_ci(trades: list[dict[str, Any]], seed: int = 20260731, runs: int = 500) -> list[float] | None:
    groups = list(defaultdict(list).values())
    grouped: dict[tuple[str, str], list[float]] = defaultdict(list)
    for trade in trades:
        grouped[(trade["symbol"], str(trade["event_time"])[:6])].append(float(trade["r"]))
    groups = list(grouped.values())
    if len(groups) < 3:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(runs):
        sample = [rng.choice(groups) for _ in groups]
        means.append(statistics.fmean(value for group in sample for value in group))
    means.sort()
    return [means[int(0.025 * (len(means) - 1))], means[int(0.975 * (len(means) - 1))]]


def _gate(trades: list[dict[str, Any]]) -> dict[str, Any]:
    oos = [trade for trade in trades if trade["split"] == "final_oos"]
    result = _summary(oos)
    def concentration(groups: dict[str, Any]) -> float:
        totals = [abs(float(item.get("net_r", 0))) for item in groups.values()]
        return max(totals) / sum(totals) if totals and sum(totals) else 0.0
    month_share = concentration(result.get("by_month", {}))
    regime_share = concentration(result.get("by_regime", {}))
    symbol_pass = result["max_symbol_abs_share"] <= 0.5
    month_pass = month_share <= 0.5
    regime_pass = regime_share <= 0.5
    positive = bool(oos) and result["net_r"] > 0
    return {"trade_count": len(oos), "positive_after_cost": positive, "minimum_trade_count_pass": len(oos) >= 30, "single_symbol_concentration_pass": symbol_pass, "single_month_concentration_pass": month_pass, "single_regime_concentration_pass": regime_pass, "max_month_abs_share": month_share, "max_regime_abs_share": regime_share, "paper_eligible": False, "decision": "candidate" if positive and len(oos) >= 30 and symbol_pass and month_pass and regime_pass else "research_only"}


def run_study(data: dict[str, list[dict[str, Any]]], config: DynamicReferenceConfig | None = None, fee_bps: float = 4.5, slippage_bps: float = 2.0) -> dict[str, Any]:
    config = config or DynamicReferenceConfig()
    bars_by_symbol = {symbol: normalize_bars(bars) for symbol, bars in data.items()}
    times_by_symbol = {symbol: [int(bar["time"]) for bar in bars] for symbol, bars in bars_by_symbol.items()}
    events = [event for symbol in sorted(data) for event in detect_events(symbol, data[symbol], config)]
    reports = {}
    for variant in VARIANTS:
        active = [event for event in events if _passes(variant, event, _breadth(events, bars_by_symbol, times_by_symbol, event))]
        positions_until: dict[str, int] = {}
        trades = []
        for event in sorted(active, key=lambda item: (item["event_time"], item["symbol"])):
            if positions_until.get(event["symbol"], -1) >= event["retest_index"]:
                continue
            trade = _trade(event, bars_by_symbol[event["symbol"]], fee_bps, slippage_bps)
            if trade:
                trade["split"] = event["split"]
                positions_until[event["symbol"]] = trade["exit_index"]
                trades.append(trade)
        summary = _summary(trades)
        reports[variant] = {"summary": summary, "bootstrap_ci_95": _bootstrap_ci(trades), "oos_gate": _gate(trades), "trades": trades}
    baseline_trades = reports["baseline"]["trades"]
    controls: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for trade in baseline_trades:
        month = datetime.fromtimestamp(int(trade["event_time"]) / 1000, timezone.utc).strftime("%Y-%m")
        controls[(trade["direction"], month, trade["symbol"])].append(float(trade["r"]))
    for variant, report in reports.items():
        deltas = []
        for trade in report["trades"]:
            month = datetime.fromtimestamp(int(trade["event_time"]) / 1000, timezone.utc).strftime("%Y-%m")
            peers = [value for (direction, control_month, symbol), values in controls.items() if direction == trade["direction"] and control_month == month and symbol != trade["symbol"] for value in values]
            if peers:
                deltas.append(float(trade["r"]) - statistics.fmean(peers))
        report["matched_control"] = {"count": len(deltas), "mean_delta_r": statistics.fmean(deltas) if deltas else None}
    return {"research_only": True, "execution_authorized": False, "config": {**config.__dict__, "fee_bps": fee_bps, "slippage_bps": slippage_bps}, "fixture_qa": validate_fixture(data), "event_count": len(events), "variants": reports}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    path = Path(args.data_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    report = run_study(data)
    report["data_path"] = str(path)
    report["data_fingerprint_sha256"] = _fingerprint(path)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "event_count": report["event_count"], "decisions": {key: value["oos_gate"]["decision"] for key, value in report["variants"].items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

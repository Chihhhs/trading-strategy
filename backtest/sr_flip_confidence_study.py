"""Confidence segmentation for the existing S/R Flip Retest setup.

No new indicator or parameter search is performed here.  The confidence
rules are fixed, interpretable labels applied only to information available
by the retest signal bar.  Dynamic Reference is evaluated only on Medium
confidence events.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from bisect import bisect_right
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from trading_strategy.backtest.sr_flip_dynamic_reference import DynamicReferenceConfig, detect_events, normalize_bars
from sr_flip_dynamic_reference_study import _breadth, _bootstrap_ci, _gate, _summary, _trade


CONFIDENCE_RULES = {
    "high": "at least 3 of 4 fixed signal-time quality checks pass",
    "medium": "exactly 2 of 4 fixed signal-time quality checks pass",
    "low": "0 or 1 of 4 fixed signal-time quality checks pass",
}


def _feature_values(event: dict[str, Any], bars: list[dict[str, Any]]) -> dict[str, Any]:
    breakout = bars[int(event["breakout_index"])]
    candle_range = float(breakout["high"]) - float(breakout["low"])
    close = float(breakout["close"])
    if candle_range <= 0:
        close_location = 0.5
    elif event["direction"] == "long":
        close_location = (close - float(breakout["low"])) / candle_range
    else:
        close_location = (float(breakout["high"]) - close) / candle_range
    strength = float(event["breakout_strength"] or 0.0)
    delay = int(event["entry_delay"])
    depth = float(event["retest_depth"] or 999.0)
    # The event's breakout strength gives the causal breakout ATR.  The
    # intervening bars are all known at the retest signal time.
    breakout_atr = candle_range / strength if strength > 0 else candle_range
    level = float(event["breakout_level"])
    tolerance = 0.25 * breakout_atr
    intervening = bars[int(event["breakout_index"]) + 1 : int(event["retest_index"])]
    if not intervening:
        cleanliness = 1.0
    else:
        held = sum(
            (float(bar["close"]) > level + tolerance if event["direction"] == "long" else float(bar["close"]) < level - tolerance)
            for bar in intervening
        )
        cleanliness = held / len(intervening)
    checks = {
        "breakout_quality": strength >= 1.0 and close_location >= 0.75,
        "retest_depth_quality": depth <= 0.5,
        "reaction_speed": delay <= 3,
        "structure_cleanliness": cleanliness >= 0.75,
    }
    score = sum(checks.values())
    confidence = "high" if score >= 3 else "medium" if score == 2 else "low"
    return {
        "breakout_strength": strength,
        "breakout_close_location": close_location,
        "retest_depth": depth,
        "reaction_speed_bars": delay,
        "structure_cleanliness": cleanliness,
        "confidence_checks": checks,
        "confidence_score": score,
        "confidence": confidence,
    }


def _annotated_events(data: dict[str, list[dict[str, Any]]], config: DynamicReferenceConfig) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, list[int]]]:
    bars_by_symbol = {symbol: normalize_bars(bars) for symbol, bars in data.items()}
    times_by_symbol = {symbol: [int(bar["time"]) for bar in bars] for symbol, bars in bars_by_symbol.items()}
    events = []
    for symbol in sorted(data):
        for event in detect_events(symbol, data[symbol], config):
            event = dict(event)
            event.update(_feature_values(event, bars_by_symbol[symbol]))
            events.append(event)
    return events, bars_by_symbol, times_by_symbol


def _dynamic_reference_pass(event: dict[str, Any], breadth: float) -> bool:
    """Fixed existing context rule; evaluated only for Medium events."""
    trend_aligned = (event["direction"] == "long" and event["regime"] == "bull") or (event["direction"] == "short" and event["regime"] == "bear")
    return trend_aligned and breadth >= 0.5


def _replay(events: list[dict[str, Any]], bars_by_symbol: dict[str, list[dict[str, Any]]], fee_bps: float = 4.5, slippage_bps: float = 2.0) -> list[dict[str, Any]]:
    positions_until: dict[str, int] = {}
    trades = []
    for event in sorted(events, key=lambda item: (item["event_time"], item["symbol"])):
        if positions_until.get(event["symbol"], -1) >= event["retest_index"]:
            continue
        trade = _trade(event, bars_by_symbol[event["symbol"]], fee_bps, slippage_bps)
        if trade:
            trade["split"] = event["split"]
            trade["confidence"] = event["confidence"]
            trade["confidence_score"] = event["confidence_score"]
            positions_until[event["symbol"]] = trade["exit_index"]
            trades.append(trade)
    return trades


def _feature_report(events: list[dict[str, Any]]) -> dict[str, Any]:
    fields = ("breakout_strength", "breakout_close_location", "retest_depth", "reaction_speed_bars", "structure_cleanliness", "confidence_score")
    return {field: {"mean": statistics.fmean(float(event[field]) for event in events) if events else None, "min": min((float(event[field]) for event in events), default=None), "max": max((float(event[field]) for event in events), default=None)} for field in fields}


def _group_report(events: list[dict[str, Any]], bars_by_symbol: dict[str, list[dict[str, Any]]], fee_bps: float, slippage_bps: float) -> dict[str, Any]:
    trades = _replay(events, bars_by_symbol, fee_bps, slippage_bps)
    return {"event_count": len(events), "feature_summary": _feature_report(events), "performance": _summary(trades), "oos_performance": _summary([trade for trade in trades if trade["split"] == "final_oos"]), "bootstrap_ci_95": _bootstrap_ci(trades), "oos_gate": _gate(trades), "trades": trades}


def run_confidence_study(data: dict[str, list[dict[str, Any]]], config: DynamicReferenceConfig | None = None, fee_bps: float = 4.5, slippage_bps: float = 2.0) -> dict[str, Any]:
    config = config or DynamicReferenceConfig()
    events, bars_by_symbol, times_by_symbol = _annotated_events(data, config)
    groups = {name: [event for event in events if event["confidence"] == name] for name in ("high", "medium", "low")}
    report = {
        "research_only": True,
        "execution_authorized": False,
        "question": "When is the base setup already strong enough to trade without additional filters?",
        "confidence_rules": CONFIDENCE_RULES,
        "signal_time_only": True,
        "costs": {"fee_bps": fee_bps, "slippage_bps": slippage_bps},
        "fixture_qa": {symbol: {"bars": len(bars), "strict_1h": all(b["time"] - a["time"] == 3_600_000 for a, b in zip(bars, bars[1:]))} for symbol, bars in bars_by_symbol.items()},
        "event_count": len(events),
        "confidence_groups": {name: _group_report(group, bars_by_symbol, fee_bps, slippage_bps) for name, group in groups.items()},
    }
    medium = groups["medium"]
    medium_base = _replay(medium, bars_by_symbol, fee_bps, slippage_bps)
    medium_dynamic_events = [event for event in medium if _dynamic_reference_pass(event, _breadth(events, bars_by_symbol, times_by_symbol, event))]
    medium_dynamic = _replay(medium_dynamic_events, bars_by_symbol, fee_bps, slippage_bps)
    base_summary = _summary(medium_base)
    dynamic_summary = _summary(medium_dynamic)
    report["medium_dynamic_reference"] = {
        "definition": "direction-aligned regime AND breadth >= 0.5; existing context only",
        "base_event_count": len(medium),
        "filtered_event_count": len(medium_dynamic_events),
        "base": {"performance": base_summary, "oos_performance": _summary([trade for trade in medium_base if trade["split"] == "final_oos"]), "oos_gate": _gate(medium_base)},
        "dynamic_reference": {"performance": dynamic_summary, "oos_performance": _summary([trade for trade in medium_dynamic if trade["split"] == "final_oos"]), "oos_gate": _gate(medium_dynamic)},
        "incremental": {
            "net_r_delta": dynamic_summary["net_r"] - base_summary["net_r"],
            "expectancy_r_delta": (dynamic_summary["expectancy_r"] - base_summary["expectancy_r"]) if dynamic_summary["expectancy_r"] is not None and base_summary["expectancy_r"] is not None else None,
            "max_drawdown_r_delta": (dynamic_summary["max_drawdown_r"] - base_summary["max_drawdown_r"]) if dynamic_summary["max_drawdown_r"] is not None and base_summary["max_drawdown_r"] is not None else None,
            "oos_net_r_delta": _gate(medium_dynamic)["trade_count"] and (sum(t["r"] for t in medium_dynamic if t["split"] == "final_oos") - sum(t["r"] for t in medium_base if t["split"] == "final_oos")),
        },
        "decision": "improves_medium_decision_quality" if _gate(medium_dynamic)["positive_after_cost"] and _gate(medium_dynamic)["single_symbol_concentration_pass"] and _gate(medium_dynamic)["single_month_concentration_pass"] and _gate(medium_dynamic)["single_regime_concentration_pass"] and (dynamic_summary["expectancy_r"] or -999) > (base_summary["expectancy_r"] or -999) else "dynamic_reference_unnecessary_or_unproven",
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    path = Path(args.data_path)
    report = run_confidence_study(json.loads(path.read_text(encoding="utf-8")))
    report["data_path"] = str(path)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "event_count": report["event_count"], "groups": {key: value["oos_gate"]["decision"] for key, value in report["confidence_groups"].items()}, "medium_decision": report["medium_dynamic_reference"]["decision"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

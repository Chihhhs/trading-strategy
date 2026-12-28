"""Research-only BTC two-layer regime/entry study primitives.

This module deliberately lives in the backtest package and is not imported by
the strategy registry, paper runner, or live runtime.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import math
import statistics
from typing import Any, Iterable, Mapping

from .sr_flip_dynamic_reference import DynamicReferenceConfig, detect_events, normalize_bars, true_range_atr


TIMEFRAME_MS = {"15m": 15 * 60_000, "1h": 60 * 60_000, "4h": 4 * 60 * 60_000, "1d": 24 * 60 * 60_000}


def _timestamp(value: Any) -> int:
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        return int(datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000)
    raise ValueError(f"unsupported timestamp: {value!r}")


def normalize_source_bars(raw: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for row in raw:
        item = dict(row)
        item["time"] = _timestamp(item.get("open_time", item.get("time")))
        rows.append(item)
    return normalize_bars(rows)


def aggregate_bars(bars: list[Mapping[str, Any]], timeframe: str) -> list[dict[str, Any]]:
    """Aggregate complete UTC buckets only; incomplete boundary buckets drop."""
    if timeframe not in TIMEFRAME_MS:
        raise ValueError(f"unsupported timeframe: {timeframe}")
    source = normalize_bars(bars)
    width = TIMEFRAME_MS[timeframe]
    grouped: dict[int, list[Mapping[str, Any]]] = defaultdict(list)
    for bar in source:
        grouped[(int(bar["time"]) // width) * width].append(bar)
    expected = width // (15 * 60_000)
    output = []
    for start in sorted(grouped):
        rows = grouped[start]
        if len(rows) != expected or any(int(b["time"]) != start + i * 15 * 60_000 for i, b in enumerate(rows)):
            continue
        output.append({
            "time": start,
            "open": float(rows[0]["open"]),
            "high": max(float(row["high"]) for row in rows),
            "low": min(float(row["low"]) for row in rows),
            "close": float(rows[-1]["close"]),
            "volume": sum(float(row.get("volume", 0.0) or 0.0) for row in rows),
        })
    return output


def _ema(values: list[float], period: int) -> list[float | None]:
    result: list[float | None] = [None] * len(values)
    if len(values) < period:
        return result
    value = sum(values[:period]) / period
    result[period - 1] = value
    alpha = 2 / (period + 1)
    for index in range(period, len(values)):
        value = alpha * values[index] + (1 - alpha) * value
        result[index] = value
    return result


def _volatility_state(bars: list[Mapping[str, Any]], index: int, period: int = 14) -> str:
    atr = true_range_atr(bars, period)
    if index >= len(atr) or atr[index] is None:
        return "unknown"
    ratio = float(atr[index]) / float(bars[index]["close"])
    return "high" if ratio >= 0.04 else "low" if ratio <= 0.015 else "normal"


def regime_snapshot(bars: list[Mapping[str, Any]], index: int) -> dict[str, Any]:
    """Return context from a completed higher-timeframe bar, never an entry."""
    closes = [float(row["close"]) for row in bars]
    fast = _ema(closes, 20)
    slow = _ema(closes, 50)
    if index < 50 or fast[index] is None or slow[index] is None:
        return {"bias": "neutral", "ema_score": 0, "structure_score": 0, "volatility": "unknown"}
    ema_score = 1 if closes[index] > fast[index] > slow[index] else -1 if closes[index] < fast[index] < slow[index] else 0
    lookback_high = max(float(row["high"]) for row in bars[index - 20 : index])
    lookback_low = min(float(row["low"]) for row in bars[index - 20 : index])
    structure_score = 1 if closes[index] > lookback_high else -1 if closes[index] < lookback_low else 0
    score = ema_score + structure_score
    return {
        "bias": "long" if score > 0 else "short" if score < 0 else "neutral",
        "ema_score": ema_score,
        "structure_score": structure_score,
        "volatility": _volatility_state(bars, index),
    }


def _completed_index(bars: list[Mapping[str, Any]], event_time: int, timeframe: str) -> int | None:
    end = int(event_time) - TIMEFRAME_MS[timeframe]
    candidates = [index for index, bar in enumerate(bars) if int(bar["time"]) <= end]
    return candidates[-1] if candidates else None


def build_regime_context(source_bars: list[Mapping[str, Any]], event_time: int) -> dict[str, Any]:
    higher = {tf: aggregate_bars(source_bars, tf) for tf in ("4h", "1d")}
    return _regime_context_from_higher(higher, event_time)


def _regime_context_from_higher(higher: Mapping[str, list[Mapping[str, Any]]], event_time: int) -> dict[str, Any]:
    snapshots = {}
    for timeframe, bars in higher.items():
        index = _completed_index(bars, event_time, timeframe)
        snapshots[timeframe] = regime_snapshot(bars, index) if index is not None else {"bias": "neutral", "volatility": "unknown"}
    biases = [snapshots[tf]["bias"] for tf in ("4h", "1d")]
    bias = "long" if biases == ["long", "long"] else "short" if biases == ["short", "short"] else "neutral"
    return {"bias": bias, "4h": snapshots["4h"], "1d": snapshots["1d"], "oi": "not_used", "funding": "not_used"}


def detect_false_breakout_reclaims(symbol: str, bars: list[Mapping[str, Any]], lookback: int = 20, atr_period: int = 14) -> list[dict[str, Any]]:
    bars = normalize_bars(bars)
    atr = true_range_atr(bars, atr_period)
    events = []
    for index in range(max(lookback, atr_period), len(bars) - 1):
        if atr[index] is None:
            continue
        level_high = max(float(row["high"]) for row in bars[index - lookback : index])
        level_low = min(float(row["low"]) for row in bars[index - lookback : index])
        current = bars[index]
        buffer = 0.10 * float(atr[index])
        direction = None
        level = None
        stop = None
        if float(current["low"]) < level_low - buffer and float(current["close"]) > level_low:
            direction, level, stop = "long", level_low, float(current["low"]) - 0.20 * float(atr[index])
        elif float(current["high"]) > level_high + buffer and float(current["close"]) < level_high:
            direction, level, stop = "short", level_high, float(current["high"]) + 0.20 * float(atr[index])
        if direction is None:
            continue
        entry = float(bars[index + 1]["open"])
        risk = abs(entry - float(stop))
        if risk <= 0:
            continue
        events.append({
            "symbol": symbol, "timeframe": "15m", "direction": direction,
            "signal_index": index, "entry_index": index + 1, "event_time": int(current["time"]),
            "level": level, "entry": entry, "stop": stop, "risk": risk,
            "regime": "unknown", "source": "false_breakout_reclaim",
        })
    return events


def _trade(event: Mapping[str, Any], bars: list[Mapping[str, Any]], target_rr: float, fee_bps: float, slippage_bps: float) -> dict[str, Any] | None:
    entry_index = int(event["entry_index"])
    if entry_index >= len(bars):
        return None
    direction = str(event["direction"])
    cost = (fee_bps + slippage_bps) / 10_000
    raw_entry = float(bars[entry_index]["open"])
    entry = raw_entry * (1 + cost if direction == "long" else 1 - cost)
    stop = float(event["stop"])
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    target = entry + target_rr * risk if direction == "long" else entry - target_rr * risk
    exit_price, exit_index, reason = float(bars[-1]["close"]), len(bars) - 1, "eod"
    mfe, mae = 0.0, 0.0
    for index in range(entry_index, len(bars)):
        bar = bars[index]
        favorable_high = float(bar["high"]) - entry if direction == "long" else entry - float(bar["low"])
        adverse_low = float(bar["low"]) - entry if direction == "long" else entry - float(bar["high"])
        mfe, mae = max(mfe, favorable_high / risk), min(mae, adverse_low / risk)
        stop_hit = float(bar["low"]) <= stop if direction == "long" else float(bar["high"]) >= stop
        target_hit = float(bar["high"]) >= target if direction == "long" else float(bar["low"]) <= target
        if stop_hit:
            exit_price, exit_index, reason = stop, index, "stop"
            break
        if target_hit:
            exit_price, exit_index, reason = target, index, "target"
            break
    exit_fill = exit_price * (1 - cost if direction == "long" else 1 + cost)
    net_return = (exit_fill / entry - 1) * (1 if direction == "long" else -1)
    return {**dict(event), "entry_index": entry_index, "exit_index": exit_index, "r": net_return / (risk / entry), "net_return": net_return, "mfe_r": mfe, "mae_r": mae, "exit_reason": reason, "fee_drag_bps": 2 * fee_bps, "slippage_bps": 2 * slippage_bps}


def summary(trades: list[Mapping[str, Any]], include_breakdown: bool = True) -> dict[str, Any]:
    values = [float(row["r"]) for row in trades]
    equity = peak = 0.0
    drawdowns = []
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdowns.append(equity - peak)
    def group(key):
        return {str(value): summary([row for row in trades if row.get(key) == value], include_breakdown=False) for value in sorted({row.get(key) for row in trades})}
    months = defaultdict(list)
    for row in trades:
        months[datetime.fromtimestamp(int(row["event_time"]) / 1000, timezone.utc).strftime("%Y-%m")].append(row)
    result = {
        "trade_count": len(values), "net_r": sum(values), "expectancy_r": statistics.fmean(values) if values else None,
        "win_rate": sum(value > 0 for value in values) / len(values) if values else None,
        "max_drawdown_r": min(drawdowns) if drawdowns else None,
        "fee_drag_bps": sum(float(row["fee_drag_bps"]) for row in trades), "slippage_bps": sum(float(row["slippage_bps"]) for row in trades),
        "exit_reasons": {reason: sum(row["exit_reason"] == reason for row in trades) for reason in sorted({row["exit_reason"] for row in trades})},
    }
    if include_breakdown:
        result["by_direction"] = group("direction")
        result["by_regime"] = group("regime")
        result["by_month"] = {month: summary(rows, include_breakdown=False) for month, rows in sorted(months.items())}
        def abs_share(groups: Mapping[str, Mapping[str, Any]]) -> float:
            totals = [abs(float(value.get("net_r", 0.0))) for value in groups.values()]
            return max(totals) / sum(totals) if totals and sum(totals) else 0.0
        result["max_abs_share"] = {
            "direction": abs_share(result["by_direction"]),
            "regime": abs_share(result["by_regime"]),
            "month": abs_share(result["by_month"]),
        }
    return result


def split_label(index: int, total: int) -> str:
    ratio = index / max(total, 1)
    return "is" if ratio < 0.6 else "validation" if ratio < 0.8 else "oos"


def run_two_layer_study(source_bars: list[Mapping[str, Any]], entry_timeframes: tuple[str, ...] = ("15m", "1h"), target_rrs: tuple[float, ...] = (1.5, 2.0), fee_bps: float = 4.5, slippage_bps: float = 2.0) -> dict[str, Any]:
    source = normalize_source_bars(source_bars)
    higher = {tf: aggregate_bars(source, tf) for tf in ("4h", "1d")}
    results = {}
    for timeframe in entry_timeframes:
        entry_bars = aggregate_bars(source, timeframe)
        regime_cache: dict[int, dict[str, Any]] = {}
        sr_config = DynamicReferenceConfig(take_profit_rr=2.0)
        sr_events = detect_events("BTC", entry_bars, sr_config)
        for event in sr_events:
            event["timeframe"] = timeframe
            event["entry_index"] = int(event["retest_index"]) + 1
            event["signal_index"] = int(event["retest_index"])
            event["source"] = "sr_flip_retest"
        if timeframe == "15m":
            fbr_events = detect_false_breakout_reclaims("BTC", entry_bars)
        else:
            fbr_events = detect_false_breakout_reclaims("BTC", entry_bars)
            for event in fbr_events:
                event["timeframe"] = timeframe
        for entry_name, events in (("sr_flip_retest", sr_events), ("false_breakout_reclaim", fbr_events)):
            for target_rr in target_rrs:
                ledger = []
                for event in sorted(events, key=lambda row: (int(row["event_time"]), row["direction"])):
                    entry_time = int(entry_bars[int(event["entry_index"])]["time"])
                    regime = regime_cache.setdefault(entry_time, _regime_context_from_higher(higher, entry_time))
                    trade_event = dict(event)
                    trade_event["regime"] = regime["bias"]
                    trade_event["regime_context"] = regime
                    trade_event["split"] = split_label(int(event["entry_index"]), len(entry_bars))
                    trade = _trade(trade_event, entry_bars, target_rr, fee_bps, slippage_bps)
                    if trade:
                        ledger.append(trade)
                baseline = [row for row in ledger]
                filtered = [row for row in ledger if (row["direction"] == "long" and row["regime"] == "long") or (row["direction"] == "short" and row["regime"] == "short")]
                results[f"{timeframe}:{entry_name}:{target_rr:g}R"] = {
                    "baseline": {"all": summary(baseline), "is": summary([r for r in baseline if r["split"] == "is"]), "validation": summary([r for r in baseline if r["split"] == "validation"]), "oos": summary([r for r in baseline if r["split"] == "oos"])},
                    "filtered": {"all": summary(filtered), "is": summary([r for r in filtered if r["split"] == "is"]), "validation": summary([r for r in filtered if r["split"] == "validation"]), "oos": summary([r for r in filtered if r["split"] == "oos"])},
                    "event_count": len(events), "baseline_trades": baseline, "filtered_trades": filtered,
                }
    return {"research_only": True, "execution_authorized": False, "source_timeframe": "15m", "results": results}

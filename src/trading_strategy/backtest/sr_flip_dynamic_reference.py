"""Causal 1h S/R-flip retest research primitives.

This module intentionally remains outside the strategy registry and live
runtime.  It emits one event per confirmed breakout level and exposes only
information available at the event bar.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class DynamicReferenceConfig:
    pivot_length: int = 3
    atr_period: int = 14
    breakout_buffer_atr: float = 0.10
    level_tolerance_atr: float = 0.25
    max_retest_bars: int = 12
    stop_buffer_atr: float = 0.20
    take_profit_rr: float = 2.0
    trend_lookback: int = 20
    volatility_lookback: int = 60
    breadth_lookback: int = 20


def _number(bar: Mapping[str, Any], *names: str) -> float | None:
    for name in names:
        if bar.get(name) is not None:
            try:
                return float(bar[name])
            except (TypeError, ValueError):
                return None
    return None


def normalize_bars(bars: Iterable[Mapping[str, Any]]) -> list[dict[str, float | int]]:
    result: list[dict[str, float | int]] = []
    for raw in bars:
        time = _number(raw, "time", "ts", "timestamp", "open_time")
        values = {key: _number(raw, key) for key in ("open", "high", "low", "close", "volume")}
        if time is None or any(values[key] is None for key in ("open", "high", "low", "close")):
            raise ValueError("each bar requires time/ts and OHLC fields")
        if values["high"] < max(values["open"], values["close"]) or values["low"] > min(values["open"], values["close"]):
            raise ValueError("bar high/low is inconsistent with open/close")
        result.append({"time": int(time), **values})
    for previous, current in zip(result, result[1:]):
        if current["time"] <= previous["time"]:
            raise ValueError("bar timestamps must be strictly increasing")
    return result


def true_range_atr(bars: list[Mapping[str, Any]], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("ATR period must be positive")
    ranges: list[float] = []
    values: list[float | None] = [None] * len(bars)
    for index, bar in enumerate(bars):
        previous_close = float(bars[index - 1]["close"]) if index else float(bar["close"])
        ranges.append(max(float(bar["high"]) - float(bar["low"]), abs(float(bar["high"]) - previous_close), abs(float(bar["low"]) - previous_close)))
        if index >= period - 1:
            values[index] = sum(ranges[index - period + 1 : index + 1]) / period
    return values


def _pivot(bars: list[Mapping[str, Any]], index: int, length: int, field: str) -> bool:
    if index < length or index + length >= len(bars):
        return False
    value = float(bars[index][field])
    neighbors = [float(bars[i][field]) for i in range(index - length, index + length + 1) if i != index]
    return value > max(neighbors) if field == "high" else value < min(neighbors)


def _regime(bars: list[Mapping[str, Any]], index: int, lookback: int) -> str:
    if index < lookback:
        return "unknown"
    change = float(bars[index]["close"]) / float(bars[index - lookback]["close"]) - 1
    return "bull" if change > 0.02 else "bear" if change < -0.02 else "sideways"


def _split(index: int, total: int) -> str:
    ratio = index / max(total, 1)
    return "in_sample" if ratio < 0.6 else "validation" if ratio < 0.8 else "final_oos"


def detect_events(symbol: str, raw_bars: Iterable[Mapping[str, Any]], config: DynamicReferenceConfig | None = None) -> list[dict[str, Any]]:
    config = config or DynamicReferenceConfig()
    bars = normalize_bars(raw_bars)
    atr = true_range_atr(bars, config.atr_period)
    if len(bars) < config.atr_period + config.pivot_length * 2 + 2:
        return []
    levels: dict[str, list[tuple[int, float]]] = {"long": [], "short": []}
    broken: set[tuple[str, int]] = set()
    events: list[dict[str, Any]] = []
    for index in range(len(bars)):
        confirmed = index - config.pivot_length
        if confirmed >= config.pivot_length:
            if _pivot(bars, confirmed, config.pivot_length, "high"):
                levels["long"].append((confirmed, float(bars[confirmed]["high"])))
            if _pivot(bars, confirmed, config.pivot_length, "low"):
                levels["short"].append((confirmed, float(bars[confirmed]["low"])))
        if index == 0 or atr[index] is None or atr[index - 1] is None:
            continue
        for direction in ("long", "short"):
            candidates = []
            for pivot_index, level in levels[direction]:
                if (direction, pivot_index) in broken:
                    continue
                previous_close = float(bars[index - 1]["close"])
                current_close = float(bars[index]["close"])
                crossed = (previous_close <= level + config.breakout_buffer_atr * atr[index - 1] and current_close > level + config.breakout_buffer_atr * atr[index]) if direction == "long" else (previous_close >= level - config.breakout_buffer_atr * atr[index - 1] and current_close < level - config.breakout_buffer_atr * atr[index])
                if crossed:
                    candidates.append((pivot_index, level))
            if not candidates:
                continue
            pivot_index, level = max(candidates, key=lambda item: item[1]) if direction == "long" else min(candidates, key=lambda item: item[1])
            for candidate, _ in candidates:
                broken.add((direction, candidate))
            anchor_field = "low" if direction == "long" else "high"
            anchor_candidates = [(p, float(bars[p][anchor_field])) for p in range(max(config.pivot_length, index - 100), index) if _pivot(bars, p, config.pivot_length, anchor_field)]
            anchor_candidates = [(p, value) for p, value in anchor_candidates if (value < level if direction == "long" else value > level)]
            if not anchor_candidates:
                continue
            anchor_index, anchor_price = max(anchor_candidates, key=lambda item: item[0])
            retest_index = invalidation_index = None
            end = min(len(bars), index + config.max_retest_bars + 1)
            for test_index in range(index + 1, end):
                tolerance = config.level_tolerance_atr * float(atr[test_index] or atr[index])
                close = float(bars[test_index]["close"])
                touches = float(bars[test_index]["low"]) <= level + tolerance and float(bars[test_index]["high"]) >= level - tolerance
                failed = close < level - tolerance if direction == "long" else close > level + tolerance
                if failed:
                    invalidation_index = test_index
                    break
                if touches:
                    retest_index = test_index
                    break
            event_index = retest_index
            if event_index is None:
                continue
            stop_pivot = anchor_price
            stop = stop_pivot - float(atr[event_index]) * config.stop_buffer_atr if direction == "long" else stop_pivot + float(atr[event_index]) * config.stop_buffer_atr
            entry = float(bars[event_index]["close"])
            risk = abs(entry - stop)
            if risk <= 0:
                continue
            breakout_range = float(bars[index]["high"]) - float(bars[index]["low"])
            atr_value = float(atr[index])
            events.append({
                "symbol": symbol, "timeframe": "1h", "direction": direction,
                "breakout_index": index, "retest_index": event_index,
                "event_time": int(bars[event_index]["time"]), "breakout_level": level,
                "entry": entry, "stop": stop, "risk": risk,
                "take_profit": entry + config.take_profit_rr * risk if direction == "long" else entry - config.take_profit_rr * risk,
                "breakout_strength": breakout_range / atr_value if atr_value else None,
                "retest_depth": abs(float(bars[event_index]["close"]) - level) / atr_value if atr_value else None,
                "entry_delay": event_index - index,
                "regime": _regime(bars, event_index, config.trend_lookback),
                "volatility": "high" if atr_value >= (sum(x for x in atr[max(0, index - config.volatility_lookback):index] if x is not None) / max(1, len([x for x in atr[max(0, index - config.volatility_lookback):index] if x is not None]))) else "low",
                "split": _split(event_index, len(bars)), "invalidation_index": invalidation_index,
            })
    return events


def config_dict(config: DynamicReferenceConfig | None = None) -> dict[str, Any]:
    return asdict(config or DynamicReferenceConfig())

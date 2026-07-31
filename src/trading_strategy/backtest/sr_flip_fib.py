"""Causal S/R-flip and Fibonacci-pullback research primitives.

This module is deliberately independent from the strategy registry and live
runtime.  It produces one immutable research row per breakout level and keeps
all timestamps causal: a pivot at ``t`` is only available at ``t+pivot_length``.
"""

from dataclasses import asdict, dataclass
from typing import Any, Iterable, Mapping


@dataclass(frozen=True)
class SRFlipFibConfig:
    pivot_length: int = 3
    atr_period: int = 14
    breakout_buffer_atr: float = 0.1
    level_tolerance_atr: float = 0.25
    fib_zone: tuple[float, float] = (0.382, 0.618)
    max_retest_bars: int = 12
    stop_buffer_atr: float = 0.2
    take_profit_rr: float = 2.0
    one_trade_per_breakout: bool = True


def _number(bar: Mapping[str, Any], *names: str) -> float | None:
    for name in names:
        value = bar.get(name)
        if value is not None:
            try:
                return float(value)
            except (TypeError, ValueError):
                return None
    return None


def bar_time(bar: Mapping[str, Any]) -> int | None:
    value = _number(bar, "time", "ts", "timestamp", "open_time")
    return int(value) if value is not None else None


def normalize_bars(bars: Iterable[Mapping[str, Any]]) -> list[dict[str, float | int]]:
    """Validate and normalize OHLCV bars without filling or sorting them."""
    normalized = []
    for raw in bars:
        time = bar_time(raw)
        values = {name: _number(raw, name) for name in ("open", "high", "low", "close", "volume")}
        if time is None or any(values[name] is None for name in ("open", "high", "low", "close")):
            raise ValueError("each bar requires time/ts and open/high/low/close")
        if values["high"] < max(values["open"], values["close"]) or values["low"] > min(values["open"], values["close"]):
            raise ValueError("bar high/low is inconsistent with open/close")
        normalized.append({"time": time, **values})
    for previous, current in zip(normalized, normalized[1:]):
        if current["time"] <= previous["time"]:
            raise ValueError("bar timestamps must be strictly increasing")
    return normalized


def true_range_atr(bars: list[Mapping[str, Any]], period: int = 14) -> list[float | None]:
    """Causal SMA ATR; the first value is available after ``period`` returns."""
    if period <= 0:
        raise ValueError("ATR period must be positive")
    values: list[float | None] = [None] * len(bars)
    true_ranges: list[float] = []
    for index, bar in enumerate(bars):
        high = float(bar["high"])
        low = float(bar["low"])
        if index == 0:
            true_ranges.append(high - low)
        else:
            previous_close = float(bars[index - 1]["close"])
            true_ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
        if index >= period - 1:
            values[index] = sum(true_ranges[index - period + 1 : index + 1]) / period
    return values


def _pivot_at(bars: list[Mapping[str, Any]], index: int, length: int, kind: str) -> bool:
    if index < length or index + length >= len(bars):
        return False
    field = "high" if kind == "high" else "low"
    value = float(bars[index][field])
    neighbors = [float(bars[i][field]) for i in range(index - length, index + length + 1) if i != index]
    return value > max(neighbors) if kind == "high" else value < min(neighbors)


def _fib_zone(low: float, high: float, zone: tuple[float, float]) -> tuple[float, float]:
    if high <= low:
        raise ValueError("Fib anchors must have high greater than low")
    shallow, deep = sorted(zone)
    return high - (high - low) * deep, high - (high - low) * shallow


def _range_intersects(bar: Mapping[str, Any], lower: float, upper: float) -> bool:
    return float(bar["high"]) >= lower and float(bar["low"]) <= upper


def _split(index: int, total: int) -> str:
    ratio = index / max(total, 1)
    if ratio < 0.6:
        return "in_sample"
    if ratio < 0.8:
        return "validation"
    return "final_oos"


def _regime(bars: list[Mapping[str, Any]], index: int, lookback: int = 20) -> str:
    if index < lookback:
        return "unknown"
    change = float(bars[index]["close"]) / float(bars[index - lookback]["close"]) - 1.0
    if change > 0.02:
        return "bull"
    if change < -0.02:
        return "bear"
    return "sideways"


def _volatility_bucket(atr: list[float | None], index: int, lookback: int = 60) -> str:
    value = atr[index]
    history = [item for item in atr[max(0, index - lookback) : index] if item is not None]
    if value is None or len(history) < 10:
        return "unknown"
    return "high" if value >= sorted(history)[int(0.7 * (len(history) - 1))] else "low"


def _event_row(
    *, symbol: str, bars: list[Mapping[str, Any]], atr: list[float | None], direction: str,
    breakout_index: int, level: float, anchor_index: int, anchor_price: float,
    fib_low: float, fib_high: float, fib_zone: tuple[float, float], retest_index: int | None,
    fib_index: int | None, confluence_index: int | None, confirmation_index: int | None,
    any_retest_index: int | None, invalidation_reason: str | None, config: SRFlipFibConfig,
) -> dict[str, Any]:
    event_index = confirmation_index or confluence_index or retest_index or fib_index or breakout_index
    current_atr = float(atr[event_index] or atr[breakout_index] or 0.0)
    stop_pivot = anchor_price
    for i in range(anchor_index + 1, event_index + 1):
        if direction == "long" and _pivot_at(bars, i - config.pivot_length, config.pivot_length, "low"):
            stop_pivot = min(stop_pivot, float(bars[i - config.pivot_length]["low"]))
        if direction == "short" and _pivot_at(bars, i - config.pivot_length, config.pivot_length, "high"):
            stop_pivot = max(stop_pivot, float(bars[i - config.pivot_length]["high"]))
    if direction == "long":
        stop = stop_pivot - current_atr * config.stop_buffer_atr
    else:
        stop = stop_pivot + current_atr * config.stop_buffer_atr
    entry = float(bars[event_index]["close"])
    risk = abs(entry - stop)
    return {
        "symbol": symbol,
        "timeframe": "1h",
        "event_time": bar_time(bars[event_index]),
        "direction": direction,
        "breakout_level": level,
        "breakout_index": breakout_index,
        "retest_index": retest_index,
        "any_retest_index": any_retest_index,
        "fib_index": fib_index,
        "confluence_index": confluence_index,
        "confirmation_index": confirmation_index,
        "event_index": event_index,
        "fib_anchors": {"low_index": breakout_index if direction == "short" else anchor_index, "low": fib_low, "high_index": anchor_index if direction == "short" else breakout_index, "high": fib_high},
        "fib_zone": {"lower": _fib_zone(fib_low, fib_high, fib_zone)[0], "upper": _fib_zone(fib_low, fib_high, fib_zone)[1]},
        "atr": current_atr,
        "stop": stop,
        "entry": entry,
        "risk": risk,
        "take_profit": entry + config.take_profit_rr * risk if direction == "long" else entry - config.take_profit_rr * risk,
        "invalidation_reason": invalidation_reason,
        "split": _split(event_index, len(bars)),
        "regime": _regime(bars, event_index),
        "volatility_bucket": _volatility_bucket(atr, event_index),
        "is_valid_breakout": True,
    }


def detect_events(symbol: str, raw_bars: Iterable[Mapping[str, Any]], config: SRFlipFibConfig | None = None) -> list[dict[str, Any]]:
    """Detect causal breakout/retest events for one symbol.

    A row is emitted for every breakout that has a valid Fib anchor.  Missing
    retests are retained as rows so condition A remains the true denominator.
    """
    config = config or SRFlipFibConfig()
    bars = normalize_bars(raw_bars)
    atr = true_range_atr(bars, config.atr_period)
    if len(bars) < max(config.atr_period, config.pivot_length * 2 + 1) + 2:
        return []
    levels = {"long": [], "short": []}
    pivots = {"high": [], "low": []}
    broken: set[tuple[str, int]] = set()
    rows = []
    for index, bar in enumerate(bars):
        confirm_pivot = index - config.pivot_length
        if confirm_pivot >= config.pivot_length:
            if _pivot_at(bars, confirm_pivot, config.pivot_length, "high"):
                levels["long"].append((confirm_pivot, index, float(bars[confirm_pivot]["high"])))
                pivots["high"].append((confirm_pivot, index, float(bars[confirm_pivot]["high"])))
            if _pivot_at(bars, confirm_pivot, config.pivot_length, "low"):
                levels["short"].append((confirm_pivot, index, float(bars[confirm_pivot]["low"])))
                pivots["low"].append((confirm_pivot, index, float(bars[confirm_pivot]["low"])))
        current_atr = atr[index]
        previous_atr = atr[index - 1] if index else None
        if current_atr is None or previous_atr is None:
            continue
        for direction in ("long", "short"):
            candidates = []
            for pivot_index, confirmed_at, level in levels[direction]:
                key = (direction, pivot_index)
                if key in broken or confirmed_at > index:
                    continue
                previous_close = float(bars[index - 1]["close"])
                if direction == "long":
                    crossed = previous_close <= level + config.breakout_buffer_atr * previous_atr and float(bar["close"]) > level + config.breakout_buffer_atr * current_atr
                else:
                    crossed = previous_close >= level - config.breakout_buffer_atr * previous_atr and float(bar["close"]) < level - config.breakout_buffer_atr * current_atr
                if crossed:
                    candidates.append((pivot_index, level))
            if not candidates:
                continue
            selected = max(candidates, key=lambda item: item[1]) if direction == "long" else min(candidates, key=lambda item: item[1])
            for pivot_index, _ in candidates:
                broken.add((direction, pivot_index))
            anchor_kind = "low" if direction == "long" else "high"
            anchors = [
                (p, float(bars[p][anchor_kind]))
                for p, confirmed_at, _ in pivots[anchor_kind]
                if p < index and confirmed_at <= index
            ]
            if direction == "long":
                anchors = [(p, value) for p, value in anchors if value < selected[1]]
                anchor = max(anchors, key=lambda item: item[0], default=None)
            else:
                anchors = [(p, value) for p, value in anchors if value > selected[1]]
                anchor = max(anchors, key=lambda item: item[0], default=None)
            if anchor is None:
                continue
            low_anchor, high_anchor = (anchor[1], float(bar["high"])) if direction == "long" else (float(bar["low"]), anchor[1])
            if high_anchor <= low_anchor:
                continue
            lower, upper = _fib_zone(low_anchor, high_anchor, config.fib_zone)
            retest_index = any_retest_index = fib_index = confluence_index = confirmation_index = None
            invalidation = None
            end = min(len(bars), index + config.max_retest_bars + 1)
            for j in range(index + 1, end):
                j_atr = float(atr[j] or current_atr)
                tolerance = config.level_tolerance_atr * j_atr
                close = float(bars[j]["close"])
                any_retest = _range_intersects(bars[j], selected[1] - tolerance, selected[1] + tolerance)
                any_retest_index = any_retest_index or (j if any_retest else None)
                if (direction == "long" and close < selected[1] - tolerance) or (direction == "short" and close > selected[1] + tolerance):
                    invalidation = "level_failure"
                    break
                if direction == "long":
                    sr = float(bars[j]["low"]) <= selected[1] + tolerance and float(bars[j]["high"]) >= selected[1] - tolerance
                    confirm = close > float(bars[j - 1]["high"]) and close > float(bars[j]["open"])
                else:
                    sr = float(bars[j]["high"]) >= selected[1] - tolerance and float(bars[j]["low"]) <= selected[1] + tolerance
                    confirm = close < float(bars[j - 1]["low"]) and close < float(bars[j]["open"])
                fib = _range_intersects(bars[j], lower, upper)
                retest_index = retest_index or (j if sr else None)
                fib_index = fib_index or (j if fib else None)
                if sr and fib:
                    confluence_index = j
                    for k in range(j + 1, end):
                        k_close = float(bars[k]["close"])
                        if direction == "long":
                            confirmation = k_close > float(bars[k - 1]["high"]) and k_close > float(bars[k]["open"])
                        else:
                            confirmation = k_close < float(bars[k - 1]["low"]) and k_close < float(bars[k]["open"])
                        if confirmation:
                            confirmation_index = k
                            break
                    break
                if confirm and (retest_index is not None or fib_index is not None):
                    # Confirmation is only associated with the combined event.
                    break
            rows.append(_event_row(
                symbol=symbol, bars=bars, atr=atr, direction=direction,
                breakout_index=index, level=selected[1], anchor_index=anchor[0], anchor_price=anchor[1],
                fib_low=low_anchor, fib_high=high_anchor, fib_zone=config.fib_zone, retest_index=retest_index,
                fib_index=fib_index, confluence_index=confluence_index, confirmation_index=confirmation_index,
                any_retest_index=any_retest_index, invalidation_reason=invalidation, config=config,
            ))
    return rows


def config_dict(config: SRFlipFibConfig | None = None) -> dict[str, Any]:
    return asdict(config or SRFlipFibConfig())

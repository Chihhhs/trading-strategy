"""Research-only 4H trend pullback strategy using a causal Fibonacci swing."""

from .base import BaseStrategy, StrategyContext, StrategySignal


def _value(config, key, default):
    if isinstance(config, dict):
        return config.get(key, default)
    parameters = getattr(config, "strategy_parameters", None) or {}
    return parameters.get(key, getattr(config, key, default))


def _ema(values, period):
    if len(values) < period:
        return None
    result = sum(values[:period]) / period
    multiplier = 2.0 / (period + 1.0)
    for value in values[period:]:
        result = (value - result) * multiplier + result
    return result


def _atr(window, period):
    if len(window) < period + 1:
        return None
    ranges = []
    for index in range(1, len(window)):
        bar = window[index]
        previous_close = float(window[index - 1]["close"])
        high = float(bar.get("high", bar["close"]))
        low = float(bar.get("low", bar["close"]))
        ranges.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return sum(ranges[-period:]) / period


def _pivots(window, left, right):
    """Return only pivots confirmed by bars to their right."""
    pivots = []
    if len(window) < left + right + 1:
        return pivots
    for index in range(left, len(window) - right):
        high = float(window[index].get("high", window[index]["close"]))
        low = float(window[index].get("low", window[index]["close"]))
        previous = window[index - left : index]
        following = window[index + 1 : index + right + 1]
        if high > max(float(bar.get("high", bar["close"])) for bar in previous + following):
            pivots.append((index, "high", high))
        if low < min(float(bar.get("low", bar["close"])) for bar in previous + following):
            pivots.append((index, "low", low))
    return sorted(pivots)


def _latest_swing(pivots):
    highs = [(index, price) for index, kind, price in pivots if kind == "high"]
    lows = [(index, price) for index, kind, price in pivots if kind == "low"]
    for high_index, high_price in reversed(highs):
        candidates = [(index, price) for index, price in lows if index < high_index]
        if candidates:
            low_index, low_price = candidates[-1]
            if high_price > low_price:
                return low_index, low_price, high_index, high_price
    return None


class TrendPullbackFibStrategy(BaseStrategy):
    name = "trend_pullback_fib"

    def _state(self, context):
        window = list(context.window or [])
        ema_period = int(_value(context.config, "ema_period", 120))
        slope_bars = int(_value(context.config, "ema_slope_bars", 5))
        left = int(_value(context.config, "pivot_left", 3))
        right = int(_value(context.config, "pivot_right", 3))
        if len(window) < ema_period + slope_bars + right + 1:
            return None
        closes = [float(bar["close"]) for bar in window]
        current = closes[-1]
        current_ema = _ema(closes, ema_period)
        prior_ema = _ema(closes[:-slope_bars], ema_period)
        pivots = _pivots(window, left, right)
        swing = _latest_swing(pivots)
        if current_ema is None or prior_ema is None or swing is None:
            return None
        low_index, swing_low, high_index, swing_high = swing
        fib_ratio = float(_value(context.config, "fib_ratio", 0.382))
        fib = swing_high - fib_ratio * (swing_high - swing_low)
        tolerance = float(_value(context.config, "fib_tolerance", 0.005))
        zone_low = fib * (1.0 - tolerance)
        zone_high = fib * (1.0 + tolerance)
        return {
            "current": current,
            "ema": current_ema,
            "ema_slope": current_ema - prior_ema,
            "pivots": pivots,
            "swing_low_index": low_index,
            "swing_low": swing_low,
            "swing_high_index": high_index,
            "swing_high": swing_high,
            "fib_ratio": fib_ratio,
            "fib": fib,
            "zone_low": zone_low,
            "zone_high": zone_high,
            "stop_pct": float(_value(context.config, "stop_pct", 0.02)),
            "stop_mode": str(_value(context.config, "stop_mode", "fixed_pct")),
            "atr": _atr(window, int(_value(context.config, "atr_period", 14))),
            "atr_multiple": float(_value(context.config, "atr_multiple", 1.5)),
            "swing_buffer": float(_value(context.config, "swing_buffer", 0.0025)),
            "trend_mode": str(_value(context.config, "trend_mode", "ema_and_slope")),
            "entry_confirmation": str(_value(context.config, "entry_confirmation", "touch")),
            "exit_mode": str(_value(context.config, "exit_mode", "pivot_break")),
            "rr_multiple": float(_value(context.config, "rr_multiple", 3.0)),
            "pivot_right": right,
        }

    def generate_signal(self, context: StrategyContext):
        state = self._state(context)
        if state is None:
            return None
        trend_mode = state["trend_mode"]
        price_ok = state["current"] > state["ema"]
        slope_ok = state["ema_slope"] > 0
        if (trend_mode == "price_ema" and not price_ok) or (trend_mode == "slope" and not slope_ok):
            return None
        if trend_mode not in ("price_ema", "slope") and not (price_ok and slope_ok):
            return None
        current_index = len(context.window) - 1
        if current_index <= state["swing_high_index"]:
            return None
        current_bar = context.window[-1]
        low = float(current_bar.get("low", current_bar["close"]))
        high = float(current_bar.get("high", current_bar["close"]))
        if low > state["zone_high"] or high < state["zone_low"]:
            return None
        confirmation = state["entry_confirmation"]
        close = float(current_bar["close"])
        if confirmation == "close_reclaim" and close < state["fib"]:
            return None
        if confirmation == "bullish" and (
            close < state["fib"] or close <= float(current_bar.get("open", close))
        ):
            return None
        # Only the first touch after the confirmed swing high is eligible.
        for bar in context.window[state["swing_high_index"] + 1 : -1]:
            bar_low = float(bar.get("low", bar["close"]))
            bar_high = float(bar.get("high", bar["close"]))
            if bar_low <= state["zone_high"] and bar_high >= state["zone_low"]:
                return None
        entry = state["fib"]
        stop_mode = state["stop_mode"]
        if stop_mode == "atr" and state["atr"]:
            stop = entry - state["atr"] * state["atr_multiple"]
        elif stop_mode == "swing_low":
            stop = state["swing_low"] * (1.0 - state["swing_buffer"])
        else:
            stop = entry * (1.0 - state["stop_pct"])
        if stop <= 0 or stop >= entry:
            return None
        tp = None
        if state["exit_mode"] == "rr":
            tp = entry + state["rr_multiple"] * (entry - stop)
        return StrategySignal(
            direction="long",
            tp=tp,
            sl=stop,
            score=1.0,
            reason="TREND_PULLBACK_FIB_0382",
            raw={**state, "entry_price": entry},
        )

    def build_exit_policy(self, *, signal=None, position=None):
        raw = signal.raw if isinstance(signal, StrategySignal) else {}
        if raw.get("exit_mode") == "rr":
            return {
                "name": "fixed_rr",
                "requires_tp": True,
                "requires_sl": True,
                "protection_event_prefix": "fib_rr",
            }
        return {
            "name": "fib_pivot_low_trailing",
            "requires_tp": False,
            "requires_sl": True,
            "protection_event_prefix": "fib_pivot_low",
        }

    def initialize_position(self, position, signal, context: StrategyContext):
        raw = signal.raw if isinstance(signal, StrategySignal) else {}
        position["fib_entry"] = raw.get("entry_price", position["entry"])
        position["fib_swing_high"] = raw.get("swing_high")
        position["fib_swing_low"] = raw.get("swing_low")
        return position

    def evaluate_open_position(self, position, context: StrategyContext):
        entry_index = int(position.get("entry_bar_index") or 0)
        right = int(_value(context.config, "pivot_right", 3))
        pivots = _pivots(
            list(context.window),
            int(_value(context.config, "pivot_left", 3)),
            right,
        )
        lows = [
            (index, price)
            for index, kind, price in pivots
            if kind == "low" and entry_index < index <= len(context.window) - right - 1
        ]
        if not lows:
            return {"exit_reason": None}
        latest_index, latest_low = lows[-1]
        if float(context.current_bar["close"]) < latest_low:
            return {"exit_reason": "FIB_PIVOT_LOW_BREAK"}
        return {"exit_reason": None}


__all__ = ["TrendPullbackFibStrategy"]

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from trading_strategy.strategies import resolve_strategy
from trading_strategy.strategies.base import StrategyContext
from trading_strategy.backtest.data import normalize_data_map


def bar(close, index, *, high=None, low=None):
    return {
        "time": f"2026-01-{index + 1:02d}T00:00:00",
        "open": close,
        "high": close if high is None else high,
        "low": close if low is None else low,
        "close": close,
        "volume": 1000,
    }


class TrendPullbackFibTest(unittest.TestCase):
    def test_clean_room_data_wrapper_is_accepted(self):
        normalized = normalize_data_map({"data": {"BTC": [{"close": 1}]}})
        self.assertEqual(normalized["BTC"][0]["close"], 1)

    def test_first_touch_generates_causal_fib_limit_entry(self):
        prices = [100 + index * 0.5 for index in range(120)]
        bars = [bar(value, index) for index, value in enumerate(prices)]
        bars.extend([
            bar(150, 120, high=151, low=149),
            bar(155, 121, high=156, low=154),
            bar(160, 122, high=161, low=159),
            bar(164, 123, high=165, low=163),
            bar(166, 124, high=167, low=165),
            bar(168, 125, high=169, low=167),
            bar(170, 126, high=171, low=169),
            bar(168, 127, high=169, low=166),
            bar(160, 128, high=161, low=150),
            bar(165, 129, high=166, low=164),
            bar(162, 130, high=160.5, low=159),
            bar(161, 131, high=163, low=159),
        ])
        strategy = resolve_strategy("trend_pullback_fib")
        signal = strategy.generate_signal(
            StrategyContext(coin="BTC", window=bars, current_bar=bars[-1], config={})
        )
        self.assertIsNotNone(signal)
        self.assertEqual(signal.reason, "TREND_PULLBACK_FIB_0382")
        self.assertAlmostEqual(signal.raw["entry_price"], signal.sl / 0.98, places=8)
        self.assertAlmostEqual(signal.raw["entry_price"], 162.60, places=1)

    def test_second_touch_is_not_a_new_entry(self):
        bars = [bar(100 + index * 0.5, index) for index in range(120)]
        bars.extend([
            bar(150, 120, high=151, low=149),
            bar(155, 121, high=156, low=154),
            bar(160, 122, high=161, low=159),
            bar(164, 123, high=165, low=163),
            bar(166, 124, high=167, low=165),
            bar(168, 125, high=169, low=167),
            bar(170, 126, high=171, low=169),
            bar(168, 127, high=169, low=166),
            bar(160, 128, high=161, low=150),
            bar(165, 129, high=166, low=164),
            bar(162, 130, high=163, low=159),
            bar(161, 131, high=163, low=159),
            bar(162, 132, high=164, low=161),
        ])
        strategy = resolve_strategy("trend_pullback_fib")
        signal = strategy.generate_signal(
            StrategyContext(coin="BTC", window=bars, current_bar=bars[-1], config={})
        )
        self.assertIsNone(signal)

    def test_confirmed_pivot_low_break_exits(self):
        strategy = resolve_strategy("trend_pullback_fib")
        bars = [bar(100 + index, index) for index in range(130)]
        bars.extend([bar(150, 130), bar(148, 131), bar(145, 132), bar(147, 133), bar(146, 134), bar(149, 135), bar(140, 136)])
        result = strategy.evaluate_open_position(
            {"entry_bar_index": 130},
            StrategyContext(coin="BTC", window=bars, current_bar=bars[-1], config={}),
        )
        self.assertEqual(result["exit_reason"], "FIB_PIVOT_LOW_BREAK")

    def test_variant_can_use_close_reclaim_and_fixed_rr(self):
        bars = [bar(100 + index * 0.5, index) for index in range(120)]
        bars.extend([
            bar(150, 120, high=151, low=149), bar(155, 121, high=156, low=154),
            bar(160, 122, high=161, low=159), bar(164, 123, high=165, low=163),
            bar(166, 124, high=167, low=165), bar(168, 125, high=169, low=167),
            bar(170, 126, high=171, low=169), bar(168, 127, high=169, low=166),
            bar(160, 128, high=161, low=150), bar(165, 129, high=166, low=164),
            bar(160, 130, high=160.5, low=159), bar(163, 131, high=164, low=162),
        ])
        strategy = resolve_strategy("trend_pullback_fib")
        signal = strategy.generate_signal(
            StrategyContext(
                coin="BTC", window=bars, current_bar=bars[-1],
                config={"entry_confirmation": "close_reclaim", "exit_mode": "rr"},
            )
        )
        self.assertIsNotNone(signal)
        self.assertIsNotNone(signal.tp)
        self.assertEqual(strategy.build_exit_policy(signal=signal)["name"], "fixed_rr")


if __name__ == "__main__":
    unittest.main()

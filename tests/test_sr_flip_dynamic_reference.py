import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from backtest.sr_flip_dynamic_reference_study import _summary, run_study
from trading_strategy.backtest.sr_flip_dynamic_reference import DynamicReferenceConfig, detect_events, normalize_bars, true_range_atr


def bars_from_closes(closes):
    return [{"time": index * 3_600_000, "open": value, "high": value + 0.2, "low": value - 0.2, "close": value, "volume": 1} for index, value in enumerate(closes)]


class SRFlipDynamicReferenceTests(unittest.TestCase):
    def test_normalizer_rejects_non_monotonic_bars(self):
        with self.assertRaises(ValueError):
            normalize_bars([{"time": 2, "open": 1, "high": 2, "low": 0, "close": 1}, {"time": 1, "open": 1, "high": 2, "low": 0, "close": 1}])

    def test_atr_has_causal_warmup(self):
        values = true_range_atr(bars_from_closes([1, 2, 3, 4]), 3)
        self.assertEqual(values[:2], [None, None])
        self.assertIsNotNone(values[2])

    def test_breakout_level_is_not_emitted_twice(self):
        bars = bars_from_closes([1, 2, 3, 2, 1, 2, 4, 3, 2, 3, 5, 4, 3, 4, 6, 5, 4] * 4)
        events = detect_events("TEST", bars, DynamicReferenceConfig(max_retest_bars=6))
        keys = [(event["direction"], event["breakout_index"], event["breakout_level"]) for event in events]
        self.assertEqual(len(keys), len(set(keys)))

    def test_summary_contains_cost_and_risk_metrics(self):
        result = _summary([{"r": 2.0, "symbol": "A", "direction": "long", "event_time": 1, "fee_drag_bps": 9.0, "slippage_bps": 4.0, "mfe_r": 2.0, "mae_r": -0.2, "exit_reason": "target"}, {"r": -1.0, "symbol": "A", "direction": "long", "event_time": 2, "fee_drag_bps": 9.0, "slippage_bps": 4.0, "mfe_r": 0.5, "mae_r": -1.0, "exit_reason": "stop"}])
        self.assertEqual(result["trade_count"], 2)
        self.assertEqual(result["expectancy_r"], 0.5)
        self.assertEqual(result["fee_drag_bps"], 18.0)

    def test_study_is_research_only(self):
        data = {"TEST": bars_from_closes([1, 2, 3, 2, 1, 2, 4, 3, 2, 3, 5, 4, 3, 4, 6, 5, 4] * 8)}
        report = run_study(data)
        self.assertTrue(report["research_only"])
        self.assertFalse(report["execution_authorized"])


if __name__ == "__main__":
    unittest.main()

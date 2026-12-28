import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from backtest.analyze_sr_flip_fib_attribution import _depth_bucket, _summary
from trading_strategy.backtest.sr_flip_fib import SRFlipFibConfig, detect_events, normalize_bars, true_range_atr


def bars_from_closes(closes):
    return [{"time": index * 3_600_000, "open": value, "high": value + 0.2, "low": value - 0.2, "close": value, "volume": 1} for index, value in enumerate(closes)]


class SRFlipFibTests(unittest.TestCase):
    def test_normalizer_rejects_unsorted_or_gapped_bars(self):
        with self.assertRaises(ValueError):
            normalize_bars([{"time": 2, "open": 1, "high": 2, "low": 0, "close": 1}, {"time": 1, "open": 1, "high": 2, "low": 0, "close": 1}])

    def test_atr_is_causal_and_has_warmup(self):
        values = true_range_atr(bars_from_closes([1, 2, 3, 4]), period=3)
        self.assertEqual(values[:2], [None, None])
        self.assertIsNotNone(values[2])

    def test_pivot_confirmation_does_not_emit_before_right_window(self):
        bars = bars_from_closes([1, 2, 3, 2, 1, 2, 3, 2, 1] * 5)
        events = detect_events("TEST", bars)
        for event in events:
            self.assertGreaterEqual(event["breakout_index"], 14)
            self.assertGreater(event["breakout_index"], event["fib_anchors"]["low_index"])

    def test_event_rows_have_no_duplicate_breakout_level(self):
        bars = bars_from_closes([1, 2, 3, 2, 1, 2, 4, 3, 2, 3, 5, 4, 3, 4, 6, 5, 4] * 4)
        events = detect_events("TEST", bars, SRFlipFibConfig(max_retest_bars=6))
        keys = [(event["direction"], event["breakout_index"], event["breakout_level"]) for event in events]
        self.assertEqual(len(keys), len(set(keys)))

    def test_event_schema_contains_required_ledger_fields(self):
        bars = bars_from_closes([1, 2, 3, 2, 1, 2, 3, 2, 1] * 5)
        events = detect_events("TEST", bars)
        if events:
            required = {"symbol", "timeframe", "event_time", "direction", "breakout_level", "breakout_index", "retest_index", "any_retest_index", "confirmation_index", "fib_anchors", "fib_zone", "atr", "stop", "risk", "split", "regime", "volatility_bucket"}
            self.assertTrue(required.issubset(events[0]))

    def test_depth_buckets_are_fixed_and_non_overlapping(self):
        self.assertEqual(_depth_bucket(0.382), "<=0.382")
        self.assertEqual(_depth_bucket(0.5), "0.382-0.500")
        self.assertEqual(_depth_bucket(0.618), "0.500-0.618")
        self.assertEqual(_depth_bucket(0.619), "0.618-0.786")

    def test_summary_reports_r_and_hit_rates(self):
        trades = [
            {"r": 2.0, "mfe_r": 2.0, "mae_r": -0.2, "hit_1r": True, "hit_2r": True, "entry_delay_from_breakout": 3, "risk_pct": 0.01},
            {"r": -1.0, "mfe_r": 0.5, "mae_r": -1.0, "hit_1r": False, "hit_2r": False, "entry_delay_from_breakout": 4, "risk_pct": 0.02},
        ]
        result = _summary(trades)
        self.assertEqual(result["trade_count"], 2)
        self.assertEqual(result["expectancy_r"], 0.5)
        self.assertEqual(result["one_r_hit_rate"], 0.5)


if __name__ == "__main__":
    unittest.main()

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from trading_strategy.backtest.btc_two_layer import aggregate_bars, build_regime_context, run_two_layer_study


def bars(count=200):
    return [{"time": i * 15 * 60_000, "open": 100 + i * 0.1, "high": 101 + i * 0.1, "low": 99 + i * 0.1, "close": 100 + i * 0.1, "volume": 1} for i in range(count)]


class BTCTwoLayerTests(unittest.TestCase):
    def test_aggregation_discards_incomplete_buckets(self):
        result = aggregate_bars(bars(17), "1h")
        self.assertEqual(len(result), 4)
        self.assertEqual(result[0]["time"], 0)

    def test_regime_uses_only_completed_higher_bars(self):
        source = bars(96 * 55)
        context = build_regime_context(source, source[-1]["time"])
        self.assertIn(context["bias"], {"long", "short", "neutral"})
        self.assertNotIn("entry", context)

    def test_study_is_research_only(self):
        report = run_two_layer_study(bars(96 * 70), entry_timeframes=("15m",), target_rrs=(1.5,))
        self.assertTrue(report["research_only"])
        self.assertFalse(report["execution_authorized"])


if __name__ == "__main__":
    unittest.main()

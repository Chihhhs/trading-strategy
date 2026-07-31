import os
import sys
import unittest

import pandas as pd


ROOT = os.path.dirname(os.path.dirname(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.route30_capital_formation_study import (  # noqa: E402
    _build_route30_signals,
    _metrics,
    _rank_series,
)


class Route30CapitalFormationTests(unittest.TestCase):
    def test_metrics_reports_distribution_and_empty_sample(self):
        self.assertEqual(_metrics([])["count"], 0)
        result = _metrics([0.01, -0.01, 0.03])
        self.assertEqual(result["count"], 3)
        self.assertAlmostEqual(result["positive_rate"], 2 / 3)

    def test_rank_series_is_cross_sectional_and_descending(self):
        values = pd.Series({"A": 0.02, "B": 0.05, "C": float("nan")})
        self.assertEqual(_rank_series(values), {"B": 1, "A": 2})

    def test_route30_signal_requires_trend_and_uses_switch_margin(self):
        index = pd.date_range("2026-01-01", periods=60, freq="4h", tz="UTC")
        closes = pd.DataFrame(index=index)
        closes["A"] = [100.0 + value * 0.2 for value in range(60)]
        closes["B"] = [100.0 + value * 0.1 for value in range(60)]
        signals = _build_route30_signals(closes)
        self.assertTrue((signals.iloc[:42] == 0.0).all().all())
        self.assertEqual(signals.iloc[-1]["A"], 1.0)
        self.assertEqual(signals.iloc[-1]["B"], 0.0)


if __name__ == "__main__":
    unittest.main()

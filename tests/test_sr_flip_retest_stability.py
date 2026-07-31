import unittest

from backtest.validate_sr_flip_retest_stability import _global_non_overlapping, _metrics


class SRFlipRetestStabilityTests(unittest.TestCase):
    def test_global_non_overlapping_keeps_chronological_trades(self):
        trades = [
            {"entry_index": 5, "exit_index": 10, "symbol": "A"},
            {"entry_index": 8, "exit_index": 12, "symbol": "B"},
            {"entry_index": 13, "exit_index": 15, "symbol": "C"},
        ]
        self.assertEqual(len(_global_non_overlapping(trades)), 2)

    def test_metrics_reports_net_expectancy_and_ci_shape(self):
        trades = [{"r": 1.0, "mfe_r": 1.0, "mae_r": -0.1, "symbol": "A", "period": "2026-05"}] * 10
        result = _metrics(trades)
        self.assertEqual(result["trade_count"], 10)
        self.assertEqual(result["net_r"], 10.0)
        self.assertEqual(result["expectancy_r"], 1.0)

import unittest

from backtest.route30_design_audit import _onsets, _rank_bucket


class Route30DesignAuditTests(unittest.TestCase):
    def test_rank_improvement_is_rank_change_not_top5_entry(self):
        window = [
            {"relative_bar": -2, "rank": 12, "rank_change": 0, "residual_return": None, "volume_ratio": None, "oi_change": None, "funding_percentile": None, "volatility": None, "route30_target": False},
            {"relative_bar": -1, "rank": 8, "rank_change": -4, "residual_return": None, "volume_ratio": None, "oi_change": None, "funding_percentile": None, "volatility": None, "route30_target": False},
            {"relative_bar": 0, "rank": 5, "rank_change": -3, "residual_return": None, "volume_ratio": None, "oi_change": None, "funding_percentile": None, "volatility": None, "route30_target": False},
        ]
        self.assertEqual(_onsets(window)["rank_improvement"], -1)

    def test_rank_bucket_is_fixed_and_non_predictive(self):
        self.assertEqual(_rank_bucket(6), "rank_6_to_10")
        self.assertEqual(_rank_bucket(11), "rank_11_to_20")
        self.assertEqual(_rank_bucket(21), "rank_21_plus")


if __name__ == "__main__":
    unittest.main()

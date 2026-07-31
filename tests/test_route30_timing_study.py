import unittest

from backtest.route30_timing_study import _classify_onsets, _onsets


class Route30TimingStudyTests(unittest.TestCase):
    def test_left_censored_state_is_not_transition(self):
        state = _classify_onsets({"oi": -12, "volume": None})
        self.assertTrue(state["oi"]["left_censored"])
        self.assertFalse(state["oi"]["transition"])
        self.assertTrue(state["volume"]["no_transition"])

    def test_fixed_persistence_requires_two_rows(self):
        base = {"rank": 10, "rank_change": -1, "price_residual": 0.01, "volume_ratio": 1.6, "oi_change": 0.06, "funding_percentile": 0.9, "volatility": 0.01, "route30_target": False}
        rows = [dict(base, relative_bar=-1), dict(base, relative_bar=0)]
        self.assertEqual(_onsets(rows)["volume"], -1)


if __name__ == "__main__":
    unittest.main()

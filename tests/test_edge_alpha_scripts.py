import unittest

from backtest.run_edge_alpha_round2 import run_segment as run_round2_segment
from backtest.run_edge_alpha_screening import run_segment as run_screening_segment


class EdgeAlphaScriptsTest(unittest.TestCase):
    def test_drawdown_includes_rebalance_costs(self):
        timestamps = [0, 1, 2]
        closes = {"BTC": [100.0, 100.0, 100.0]}
        funding = {"BTC": [0.0, 0.0, 0.0]}

        def signal(*args):
            return {"BTC": 1.0} if args[-1] == 0 else {}

        for run_segment in (run_round2_segment, run_screening_segment):
            result = run_segment(
                signal,
                timestamps,
                closes,
                funding,
                0,
                len(timestamps),
                rebalance=1,
            )
            self.assertGreater(result["max_drawdown_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()

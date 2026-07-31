import os
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.route30_preleader_prediction_study import (  # noqa: E402
    _attach_route30_labels,
    _bucket,
)


class Route30PreleaderPredictionTests(unittest.TestCase):
    def test_fixed_buckets_do_not_fit_to_input_distribution(self):
        self.assertEqual(_bucket("volume_ratio_24", 1.5), "expansion_ge_1.5x")
        self.assertEqual(_bucket("rank_12", 7), "rank_6_to_10")
        self.assertEqual(_bucket("btc_trend_42", -0.01), "btc_negative")
        self.assertEqual(_bucket("funding_percentile_30d_proxy", None), "missing")

    def test_initial_failure_is_only_labeled_after_route30_entry(self):
        events = [
            {"event_kind": "preleader_candidate", "coin": "A", "bar_index": 10},
            {"event_kind": "route30_entry", "coin": "A", "bar_index": 13, "failure_class": "initial_failure"},
            {"event_kind": "preleader_candidate", "coin": "B", "bar_index": 10},
        ]
        _attach_route30_labels(events)
        self.assertTrue(events[0]["future_route30_entry_within_6"])
        self.assertTrue(events[0]["future_route30_initial_failure"])
        self.assertFalse(events[2]["future_route30_entry_within_6"])
        self.assertFalse(events[2]["future_route30_initial_failure"])


if __name__ == "__main__":
    unittest.main()

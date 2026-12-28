import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from backtest.sr_flip_confidence_study import _feature_values, run_confidence_study
from trading_strategy.backtest.sr_flip_dynamic_reference import detect_events


def bars_from_closes(closes):
    return [{"time": index * 3_600_000, "open": value, "high": value + 0.2, "low": value - 0.2, "close": value, "volume": 1} for index, value in enumerate(closes)]


class SRFlipConfidenceStudyTests(unittest.TestCase):
    def test_features_are_signal_time_and_have_fixed_confidence_bucket(self):
        bars = bars_from_closes([1, 2, 3, 2, 1, 2, 4, 3, 2, 3, 5, 4, 3, 4, 6, 5, 4] * 4)
        events = detect_events("TEST", bars)
        self.assertTrue(events)
        features = _feature_values(events[0], bars)
        self.assertIn(features["confidence"], {"high", "medium", "low"})
        self.assertEqual(features["confidence_score"], sum(features["confidence_checks"].values()))

    def test_study_keeps_dynamic_reference_medium_only_and_research_only(self):
        data = {"TEST": bars_from_closes([1, 2, 3, 2, 1, 2, 4, 3, 2, 3, 5, 4, 3, 4, 6, 5, 4] * 8)}
        report = run_confidence_study(data)
        self.assertTrue(report["research_only"])
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["medium_dynamic_reference"]["base_event_count"], report["confidence_groups"]["medium"]["event_count"])
        self.assertIn(report["medium_dynamic_reference"]["decision"], {"improves_medium_decision_quality", "dynamic_reference_unnecessary_or_unproven"})


if __name__ == "__main__":
    unittest.main()

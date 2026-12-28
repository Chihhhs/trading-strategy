import unittest

from backtest.liquidation_event_study import BAR_MS, LOOKBACK_MS, detect_events, run_event_study


class LiquidationEventStudyTest(unittest.TestCase):
    def test_detector_uses_only_prior_30_days_and_keeps_dominant_side(self):
        start = 1_700_000_000_000
        rows = []
        for index in range(8641 + 13):
            rows.append({"timestamp": start + index * BAR_MS, "coin": "BTC", "close": 100.0,
                         "liquidation_long_usd": 10.0, "liquidation_short_usd": 10.0})
        event_time = start + (8640 + 1) * BAR_MS
        rows[-13].update({"timestamp": event_time, "close": 100.0, "liquidation_long_usd": 10_000.0,
                          "liquidation_short_usd": 20_000.0})
        events = detect_events({"BTC": [{"timestamp": row["timestamp"], "close": row["close"], "long": row["liquidation_long_usd"], "short": row["liquidation_short_usd"]} for row in rows]})
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["side"], "short")
        self.assertEqual(events[0]["lookback_bars"], 8640)

    def test_event_study_reports_reversion_after_long_liquidation(self):
        start = 1_700_000_000_000
        rows = []
        for index in range(8640 + 13):
            rows.append({"timestamp": start + index * BAR_MS, "coin": "ETH", "close": 100.0,
                         "liquidation_long_usd": 1.0, "liquidation_short_usd": 1.0})
        event_index = 8640
        rows[event_index].update({"liquidation_long_usd": 1000.0, "close": 90.0})
        for offset in (1, 3, 6, 12):
            rows[event_index + offset]["close"] = 100.0
        report = run_event_study(rows)
        self.assertEqual(report["counts"]["events"], 1)
        self.assertAlmostEqual(report["by_side"]["long"]["1h"]["mean_bps"], 1111.111111111111)
        self.assertEqual(report["decision"], "HOLD")

    def test_insufficient_history_does_not_create_event(self):
        rows = [{"timestamp": index * BAR_MS, "coin": "BTC", "close": 100.0,
                 "liquidation_long_usd": 1_000_000.0, "liquidation_short_usd": 0.0} for index in range(100)]
        self.assertEqual(run_event_study(rows)["counts"]["events"], 0)


if __name__ == "__main__":
    unittest.main()

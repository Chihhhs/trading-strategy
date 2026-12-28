import unittest

from backtest.leverage_unwind_event_study import BAR_MS, DAY_MS, classify_recovery, run_event_study


class LeverageUnwindEventStudyTest(unittest.TestCase):
    def test_recovery_classification_is_frozen_at_one_hour(self):
        self.assertEqual(classify_recovery(100.0, 90.0, 101.0), "Full Recovery")
        self.assertEqual(classify_recovery(100.0, 90.0, 95.0), "Partial Recovery")
        self.assertEqual(classify_recovery(100.0, 90.0, 90.0), "Continued Decline")

    def test_proxy_event_labels_price_direction_and_reversion(self):
        start = 1_700_000_000_000
        derivatives = {"BTC": [{"time": start + day * DAY_MS, "open_interest": 1000.0 if day < 31 else 800.0} for day in range(32)]}
        prices = {"BTC": []}
        for index in range(31 * 24 * 4 + 8):
            prices["BTC"].append({"open_time": start + index * BAR_MS, "close": 100.0, "quote_volume": 100.0})
        event_index = 31 * 24 * 4
        prices["BTC"][event_index].update({"close": 90.0, "quote_volume": 100_000.0})
        for offset in (1, 2, 4):
            prices["BTC"][event_index + offset]["close"] = 100.0
        report = run_event_study(prices, derivatives)
        self.assertGreaterEqual(report["coverage"]["events"], 1)
        self.assertEqual(report["events"][0]["direction"], "long_unwind")
        self.assertAlmostEqual(report["events"][0]["outcomes"]["1h"]["reversion_return_bps"], 1111.111111111111)


if __name__ == "__main__":
    unittest.main()

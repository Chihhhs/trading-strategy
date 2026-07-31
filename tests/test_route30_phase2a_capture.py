import unittest

from backtest.route30_phase2a_capture import documented_aggressor_sign, normalize_asset_context, normalize_trade


class Route30Phase2ACaptureTests(unittest.TestCase):
    def test_documented_side_mapping_is_deterministic_and_unknown_is_null(self):
        self.assertEqual(documented_aggressor_sign("B"), 1)
        self.assertEqual(documented_aggressor_sign("A"), -1)
        self.assertIsNone(documented_aggressor_sign("unknown"))
        self.assertIsNone(documented_aggressor_sign(None))

    def test_trade_preserves_raw_side_and_disables_aggressor_field(self):
        row = normalize_trade({"coin": "BTC", "tid": 1, "time": 1000, "px": "1", "sz": "2", "side": "B"}, captured_at_ms=2000, session_id="s")
        self.assertEqual(row["raw_side"], "B")
        self.assertIsNone(row["aggressor_side"])
        self.assertFalse(row["aggressor_side_validated"])
        self.assertEqual(row["websocket_session_id"], "s")

    def test_context_keeps_local_timestamp_when_exchange_timestamp_absent(self):
        row = normalize_asset_context({"coin": "BTC", "ctx": {"openInterest": "10", "markPx": "2", "oraclePx": "2.1"}}, captured_at_ms=2000, session_id="s")
        self.assertIsNone(row["exchange_timestamp_ms"])
        self.assertEqual(row["local_capture_timestamp_ms"], 2000)
        self.assertEqual(row["open_interest"], "10")


if __name__ == "__main__":
    unittest.main()

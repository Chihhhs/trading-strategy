import json
import tempfile
import unittest
from pathlib import Path

from backtest.route30_phase2a_audit import _audit


class Route30Phase2AAuditTests(unittest.TestCase):
    def test_empty_capture_cannot_pass_or_enable_formal_study(self):
        with tempfile.TemporaryDirectory() as directory:
            result = _audit(Path(directory))
            self.assertEqual(result["decision"], "E_COLLECTION_OR_SAMPLE_INSUFFICIENT")
            self.assertFalse(result["formal_timing_study_run"])

    def test_duplicate_trade_id_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(json.dumps({"aggressor_side_validated": False}), encoding="utf-8")
            row = {"venue": "hyperliquid", "symbol": "BTC", "exchange_trade_id": "1", "exchange_timestamp_ms": 1000, "local_capture_timestamp_ms": 1001, "price": "1", "quantity": "1", "raw_side": "B", "websocket_session_id": "s"}
            (root / "trades.jsonl").write_text(json.dumps(row) + "\n" + json.dumps(row) + "\n", encoding="utf-8")
            result = _audit(root)
            self.assertEqual(result["counts"]["duplicate_trade_keys"], 1)
            self.assertIn("duplicates", result["blocking_reasons"])


if __name__ == "__main__":
    unittest.main()

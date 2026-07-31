import json
import tempfile
import unittest
from pathlib import Path

from backtest.route30_microstructure_data_audit import _dataset_audit


class Route30MicrostructureDataAuditTests(unittest.TestCase):
    def test_missing_venue_fields_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(json.dumps({"source": "Hyperliquid public info endpoint", "capture_mode": "bounded_rest_polling"}), encoding="utf-8")
            (root / "trades.jsonl").write_text(json.dumps({"exchange_time_ms": 1, "captured_at_ms": 2, "coin": "BTC", "venue": "hyperliquid", "price": "1", "size": "1", "trade_id": "1", "exchange_side": "B"}) + "\n", encoding="utf-8")
            audit = _dataset_audit(root)
            self.assertEqual(audit["field_coverage"]["venue_open_interest"]["venue_oi"], 0)
            self.assertFalse(audit["raw_side"]["mapping_validated"])
            self.assertFalse(audit["bucket_readiness"]["1m"])


if __name__ == "__main__":
    unittest.main()

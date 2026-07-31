import json
import tempfile
import unittest
from pathlib import Path

from backtest.route30_phase2b_health_check import audit


class Route30Phase2BHealthTests(unittest.TestCase):
    def test_stale_required_stream_is_failed_without_research_statistics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(json.dumps({
                "symbols": ["BTC"], "collector_version": "phase2a-ws-v1.1",
                "planned_duration_seconds": 604800, "status": "starting",
            }), encoding="utf-8")
            row = {"symbol": "BTC", "local_capture_timestamp_ms": 1000, "exchange_timestamp_ms": 1000,
                   "exchange_trade_id": "1", "raw_side": "B", "raw_payload_hash": "h"}
            (root / "trades.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = audit(root, now_ms=1000 + 181000)
            self.assertEqual(result["classification"], "FAILED")
            self.assertTrue(result["research_frozen"])
            self.assertFalse(result["research_statistics_generated"])
            self.assertFalse(result["formal_timing_study_run"])

    def test_known_side_and_clean_jsonl_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(json.dumps({
                "symbols": ["BTC"], "collector_version": "phase2a-ws-v1.1",
                "planned_duration_seconds": 604800, "status": "starting",
            }), encoding="utf-8")
            row = {"symbol": "BTC", "local_capture_timestamp_ms": 1000, "exchange_timestamp_ms": 1000,
                   "exchange_trade_id": "1", "raw_side": "B", "raw_payload_hash": "h"}
            for name in ("trades.jsonl", "asset_context.jsonl", "bbo.jsonl"):
                (root / name).write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = audit(root, now_ms=1100)
            self.assertEqual(result["streams"]["trades"]["unknown_side_count"], 0)
            self.assertFalse(result["streams"]["trades"]["truncated_final_line"])
            self.assertFalse(result["research_statistics_generated"])


if __name__ == "__main__":
    unittest.main()

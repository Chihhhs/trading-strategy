import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


class OrderAbsorptionResearchTest(unittest.TestCase):
    def test_normalizes_l2_and_preserves_raw_payload(self):
        from trading_strategy.backtest.order_absorption import normalize_l2_snapshot

        payload = {"coin": "BTC", "time": 123, "levels": [[{"px": "100", "sz": "2", "n": 1}], [{"px": "101", "sz": "3", "n": 2}]]}
        record = normalize_l2_snapshot(payload, "btc", captured_at_ms=456)
        self.assertEqual(record["record_type"], "l2_snapshot")
        self.assertEqual(record["coin"], "BTC")
        self.assertEqual(record["exchange_time_ms"], 123)
        self.assertEqual(record["raw_payload"], payload)

    def test_normalizes_trades_without_claiming_aggressor_identity(self):
        from trading_strategy.backtest.order_absorption import normalize_recent_trades

        rows = normalize_recent_trades(
            [{"coin": "BTC", "side": "A", "px": "100", "sz": "0.1", "time": 123, "tid": 7}],
            "BTC",
            captured_at_ms=456,
        )
        self.assertEqual(rows[0]["exchange_side"], "A")
        self.assertNotIn("aggressor_side", rows[0])
        self.assertEqual(rows[0]["trade_id"], "7")
        self.assertNotIn("users", rows[0]["raw_payload"])

    def test_append_jsonl_is_append_only_and_replayable(self):
        from trading_strategy.backtest.order_absorption import append_jsonl

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.jsonl"
            self.assertEqual(append_jsonl(path, [{"n": 1}]), 1)
            self.assertEqual(append_jsonl(path, [{"n": 2}]), 1)
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows, [{"n": 1}, {"n": 2}])

    def test_collector_deduplicates_recent_trades(self):
        from backtest.collect_order_absorption_data import collect_once

        payloads = {
            ("l2Book", "BTC"): {"coin": "BTC", "time": 1, "levels": [[], []]},
            ("recentTrades", "BTC"): [{"coin": "BTC", "side": "A", "px": "100", "sz": "0.1", "time": 1, "tid": 7}],
        }

        def request_json(payload):
            return payloads[(payload["type"], payload["coin"])]

        with tempfile.TemporaryDirectory() as directory:
            seen = set()
            first = collect_once(("BTC",), Path(directory), request_json=request_json, seen_trade_ids=seen)
            second = collect_once(("BTC",), Path(directory), request_json=request_json, seen_trade_ids=seen)
            trades = (Path(directory) / "trades.jsonl").read_text(encoding="utf-8").splitlines()
            logs = (Path(directory) / "collector_log.jsonl").read_text(encoding="utf-8").splitlines()
            event_ledger = Path(directory) / "event_ledger.jsonl"
            self.assertTrue(event_ledger.exists())
        self.assertEqual(first["cycles"][0]["trade_count"], 1)
        self.assertEqual(second["cycles"][0]["trade_count"], 0)
        self.assertEqual(len(trades), 1)
        self.assertEqual(len(logs), 2)

    def test_qa_report_is_raw_pass_but_underpowered_without_events(self):
        from trading_strategy.backtest.order_absorption import write_qa_report

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(
                json.dumps({"research_id": "order_absorption_v1", "coins": ["BTC"]}),
                encoding="utf-8",
            )
            (root / "l2_snapshots.jsonl").write_text(
                json.dumps({
                    "research_id": "order_absorption_v1",
                    "schema_version": 1,
                    "coin": "BTC",
                    "bids": [{"px": "100", "sz": "1"}],
                    "asks": [{"px": "101", "sz": "1"}],
                    "exchange_time_ms": 1000,
                    "captured_at_ms": 1100,
                }) + "\n",
                encoding="utf-8",
            )
            (root / "trades.jsonl").write_text(
                json.dumps({
                    "research_id": "order_absorption_v1",
                    "schema_version": 1,
                    "coin": "BTC",
                    "trade_id": "1",
                }) + "\n",
                encoding="utf-8",
            )
            (root / "collector_log.jsonl").write_text(
                json.dumps({
                    "research_id": "order_absorption_v1",
                    "schema_version": 1,
                    "l2_status": "ok",
                    "trades_status": "ok",
                    "orders_enabled": False,
                }) + "\n",
                encoding="utf-8",
            )
            (root / "event_ledger.jsonl").touch()
            report = write_qa_report(root)
            saved = json.loads((root / "qa_report.json").read_text(encoding="utf-8"))
            decisions = (root / "research_log.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(report["decision"], "NEXT")
        self.assertEqual(report["qa_status"], "PASS_RAW_UNDERPOWERED")
        self.assertTrue(all(report["checks"].values()))
        self.assertEqual(saved["counts"]["event_rows"], 0)
        self.assertEqual(len(decisions), 1)

    def test_persistent_execution_records_have_separate_research_id(self):
        from trading_strategy.backtest.persistent_order_execution import normalize_recent_trades

        rows = normalize_recent_trades(
            [{"coin": "BTC", "side": "B", "px": "100", "sz": "1", "time": 10, "tid": 3}],
            "BTC",
            captured_at_ms=20,
        )
        self.assertEqual(rows[0]["research_id"], "persistent_order_execution_v1")
        self.assertEqual(rows[0]["trade_id"], "3")
        self.assertNotIn("aggressor_side", rows[0])

    def test_persistent_l2_snapshot_normalizes_mid_price(self):
        from trading_strategy.backtest.persistent_order_execution import normalize_l2_snapshot

        row = normalize_l2_snapshot(
            {"coin": "BTC", "time": 10, "levels": [[{"px": "100", "sz": "1"}], [{"px": "102", "sz": "1"}]]},
            "BTC",
            captured_at_ms=20,
        )
        self.assertEqual(row["record_type"], "mid_snapshot")
        self.assertEqual(row["mid_price"], "101.0")

    def test_clean_capture_split_excludes_error_boundary(self):
        from backtest.split_persistent_order_execution_capture import split_clean_segment

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            target = Path(directory) / "clean"
            source.mkdir()
            (source / "collector_log.jsonl").write_text(
                "\n".join([
                    json.dumps({"captured_at_ms": 100, "error": "bad l2"}),
                    json.dumps({"captured_at_ms": 200, "error": None}),
                ]) + "\n",
                encoding="utf-8",
            )
            for filename in ("trades.jsonl", "mid_snapshots.jsonl"):
                (source / filename).write_text(
                    "\n".join([
                        json.dumps({"captured_at_ms": 100, "n": 1}),
                        json.dumps({"captured_at_ms": 200, "n": 2}),
                    ]) + "\n",
                    encoding="utf-8",
                )
            manifest = split_clean_segment(source, target)
            included = [json.loads(line) for line in (target / "trades.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(manifest["clean_start_captured_at_ms"], 101)
        self.assertEqual([row["n"] for row in included], [2])

    def test_persistent_execution_qa_is_raw_pass_but_underpowered(self):
        from trading_strategy.backtest.persistent_order_execution import write_qa_report

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "manifest.json").write_text(
                json.dumps({"research_id": "persistent_order_execution_v1", "coins": ["BTC"]}),
                encoding="utf-8",
            )
            (root / "trades.jsonl").write_text(json.dumps({
                "research_id": "persistent_order_execution_v1",
                "schema_version": 1,
                "coin": "BTC",
                "trade_id": "1",
                "price": "100",
                "size": "1",
            }) + "\n", encoding="utf-8")
            (root / "collector_log.jsonl").write_text(json.dumps({
                "research_id": "persistent_order_execution_v1",
                "schema_version": 1,
                "trades_status": "ok",
                "orders_enabled": False,
            }) + "\n", encoding="utf-8")
            (root / "event_ledger.jsonl").touch()
            report = write_qa_report(root)
        self.assertEqual(report["decision"], "NEXT")
        self.assertEqual(report["qa_status"], "PASS_RAW_UNDERPOWERED")
        self.assertTrue(all(report["checks"].values()))

    def test_persistent_event_study_uses_fixed_buckets_and_no_future_fill(self):
        from backtest.persistent_order_execution_event_study import build_flow_buckets, detect_events, attach_outcomes, _mid_index

        trades = []
        for offset, side in ((0, "B"), (10_000, "B"), (20_000, "B"), (60_000, "B"), (70_000, "B"), (80_000, "B")):
            trades.append({
                "research_id": "persistent_order_execution_v1",
                "coin": "BTC",
                "exchange_time_ms": 1_700_000_000_000 + offset,
                "exchange_side": side,
                "price": "100",
                "size": "1",
            })
        buckets = build_flow_buckets(trades)
        events = detect_events(buckets)
        mids = [
            {"research_id": "persistent_order_execution_v1", "coin": "BTC", "exchange_time_ms": 1_700_000_000_000, "mid_price": "100"},
            {"research_id": "persistent_order_execution_v1", "coin": "BTC", "exchange_time_ms": 1_700_060_000_000, "mid_price": "101"},
        ]
        ledger = attach_outcomes(events, _mid_index(mids))
        self.assertEqual(len(buckets), 2)
        self.assertEqual(len(events), 1)
        self.assertFalse(ledger[0]["complete"])
        self.assertIsNone(ledger[0]["outcomes"]["5m"]["target_mid"])


if __name__ == "__main__":
    unittest.main()

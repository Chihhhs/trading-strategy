"""Derive a clean, contiguous capture segment without mutating raw evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trading_strategy.backtest.persistent_order_execution import RESEARCH_ID, SCHEMA_VERSION


RAW_FILES = ("trades.jsonl", "mid_snapshots.jsonl", "collector_log.jsonl")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def split_clean_segment(source_dir: str | Path, output_dir: str | Path) -> dict[str, Any]:
    source = Path(source_dir)
    output = Path(output_dir)
    parent_manifest = {}
    if (source / "manifest.json").exists():
        parent_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    logs = _read_jsonl(source / "collector_log.jsonl")
    error_times = [int(row["captured_at_ms"]) for row in logs if row.get("error") and row.get("captured_at_ms") is not None]
    if not error_times:
        raise ValueError("source capture has no recorded error boundary")
    clean_start_ms = max(error_times) + 1
    output.mkdir(parents=True, exist_ok=True)
    counts = {}
    for filename in RAW_FILES:
        rows = _read_jsonl(source / filename)
        filtered = [row for row in rows if int(row.get("captured_at_ms", -1)) >= clean_start_ms]
        _write_jsonl(output / filename, filtered)
        counts[filename] = {"source": len(rows), "included": len(filtered), "excluded": len(rows) - len(filtered)}
    (output / "event_ledger.jsonl").write_text("", encoding="utf-8")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "research_id": RESEARCH_ID,
        "record_type": "clean_capture_manifest",
        "status": "clean_segment_ready",
        "source_parent": str(source.resolve()),
        "clean_start_captured_at_ms": clean_start_ms,
        "coins": parent_manifest.get("coins", []),
        "raw_files": list(RAW_FILES),
        "derived_files": ["flow_buckets.jsonl", "event_ledger.jsonl", "qa_report.json", "event_study_report.json", "research_log.jsonl"],
        "orders_enabled": False,
        "excluded_error_boundary": "all records at or before the last recorded collector error",
        "counts": counts,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(prog="split_persistent_order_execution_capture")
    parser.add_argument("--source-dir", default="data/research/persistent_order_execution_v1")
    parser.add_argument("--output-dir", default="data/research/persistent_order_execution_v1_clean")
    args = parser.parse_args(argv)
    print(json.dumps(split_clean_segment(args.source_dir, args.output_dir), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

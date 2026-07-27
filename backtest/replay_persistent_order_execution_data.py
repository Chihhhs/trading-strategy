"""Replay and QA persistent_order_execution_v1 raw records."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from trading_strategy.backtest.persistent_order_execution import write_qa_report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="replay_persistent_order_execution_data")
    parser.add_argument("--input-dir", default="data/research/persistent_order_execution_v1")
    args = parser.parse_args(argv)
    report = write_qa_report(Path(args.input_dir))
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

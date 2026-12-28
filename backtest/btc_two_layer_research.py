"""Run the BTC two-layer research study without touching paper/live state."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.btc_two_layer import run_two_layer_study


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--entry-timeframes", default="15m,1h")
    args = parser.parse_args(argv)
    path = Path(args.data_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    report = run_two_layer_study(payload["BTC"], tuple(args.entry_timeframes.split(",")))
    report["data_path"] = str(path)
    report["data_fingerprint_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    report["entry_timeframes_requested"] = args.entry_timeframes.split(",")
    report["data_limitations"] = {"5m": "not_available_in_fixture", "oi": "not_used_in_phase_1", "funding": "not_used_in_phase_1"}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "result_count": len(report["results"]), "research_only": report["research_only"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

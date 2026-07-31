"""Run a short second collector process and verify append-only restart behavior."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


RAW_FILES = ("smoke_trades.jsonl", "smoke_asset_context.jsonl", "smoke_bbo.jsonl", "smoke_events.jsonl")


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def run_check(output_dir, duration_seconds=30):
    root = Path(output_dir)
    before = {}
    for name in RAW_FILES:
        data = (root / name).read_bytes() if (root / name).exists() else b""
        before[name] = {"size": len(data), "sha256": _digest(data), "prefix": data}
    command = [sys.executable, str(Path(__file__).with_name("route30_phase2a_smoke_test.py")), "--output-dir", str(root), "--duration-seconds", str(duration_seconds), "--reconnect-after-seconds", "999999"]
    process = subprocess.run(command, cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=False)
    after = {}
    prefix_preserved = True
    appended = True
    for name in RAW_FILES:
        data = (root / name).read_bytes() if (root / name).exists() else b""
        after[name] = {"size": len(data), "sha256": _digest(data)}
        prefix_preserved = prefix_preserved and data.startswith(before[name]["prefix"])
        appended = appended and len(data) >= before[name]["size"]
    result = {
        "restart_check_passed": process.returncode == 0 and prefix_preserved and appended,
        "child_returncode": process.returncode,
        "child_stdout": process.stdout[-2000:],
        "child_stderr": process.stderr[-2000:],
        "prefix_preserved": prefix_preserved,
        "append_only_size_check": appended,
        "before": {name: {"size": value["size"], "sha256": value["sha256"]} for name, value in before.items()},
        "after": after,
        "raw_files": list(RAW_FILES),
        "formal_timing_study_run": False,
        "execution_authorized": False,
    }
    (root / "restart_append_only_report.json").write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("data/research/route30_phase2a"))
    parser.add_argument("--duration-seconds", type=int, default=30)
    args = parser.parse_args(argv)
    result = run_check(args.output_dir, args.duration_seconds)
    print(json.dumps({"restart_check_passed": result["restart_check_passed"], "prefix_preserved": result["prefix_preserved"], "append_only_size_check": result["append_only_size_check"]}, indent=2))
    return 0 if result["restart_check_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

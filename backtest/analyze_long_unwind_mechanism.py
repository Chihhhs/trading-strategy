"""Single-factor review of whether Long Unwind is exhaustion or repricing."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median


def _bucket(pretrend_bps):
    if pretrend_bps <= -100.0:
        return "Exhaustion candidate: pretrend <= -100 bps"
    if pretrend_bps >= 100.0:
        return "Repricing candidate: pretrend >= +100 bps"
    return "Neutral: -100 to +100 bps"


def _summarize(rows):
    one_hour = [row["event"]["outcomes"].get("1h") for row in rows if row["event"]["outcomes"].get("1h") is not None]
    four_hour = [row["event"]["outcomes"].get("4h") for row in rows if row["event"]["outcomes"].get("4h") is not None]
    differences = [row["event"]["outcomes"].get("1h") - row["control"]["outcomes"].get("1h")
                   for row in rows if row["event"]["outcomes"].get("1h") is not None and row["control"]["outcomes"].get("1h") is not None]
    return {"events": len(rows), "event_1h_mean_bps": mean(one_hour) if one_hour else None,
            "event_1h_median_bps": median(one_hour) if one_hour else None,
            "event_1h_positive_ratio": sum(value > 0 for value in one_hour) / len(one_hour) if one_hour else None,
            "event_4h_mean_bps": mean(four_hour) if four_hour else None,
            "matched_1h_difference_mean_bps": mean(differences) if differences else None,
            "matched_1h_difference_positive_ratio": sum(value > 0 for value in differences) / len(differences) if differences else None}


def run(paths):
    report = {}
    for label, path in paths.items():
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        groups = {}
        for pair in data.get("pairs", []):
            event = pair["event"]
            groups.setdefault(_bucket(event["pretrend_4h_bps"]), []).append(pair)
        report[label] = {bucket: _summarize(rows) for bucket, rows in sorted(groups.items())}
        report[label]["all"] = _summarize(data.get("pairs", []))
    return {"research_id": "long_unwind_mechanism_single_factor_v1", "factor": "pre-event 4h price trend",
            "thresholds": {"exhaustion_candidate_lte_bps": -100.0, "repricing_candidate_gte_bps": 100.0},
            "results": report, "decision": "HOLD"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", action="append", nargs=2, metavar=("LABEL", "PATH"), required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    report = run(dict(args.input))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

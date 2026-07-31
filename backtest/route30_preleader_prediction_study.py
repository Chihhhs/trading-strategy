"""Single-factor prediction study for Route30 preleader candidates.

The input ledger is produced by ``route30_capital_formation_study.py``.  This
module adds only fixed, interpretable factor buckets and forward labels.  It
does not fit a model, create a composite score, or change Route30/paper/live.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path


DEFAULT_INPUT = Path("data/research_artifacts/route30_capital_formation_study.json")
DEFAULT_OUTPUT = Path("data/research_artifacts/route30_preleader_prediction_study.json")
HORIZONS = (1, 3, 6)
MIN_BIN_EVENTS = 30


FACTOR_LABELS = {
    "oi_change_7d_proxy": "OI change 7d",
    "oi_z_30d_proxy": "OI z-score 30d",
    "volume_ratio_24": "Volume ratio",
    "funding_percentile_30d_proxy": "Funding percentile",
    "momentum_3": "Price momentum 3",
    "momentum_6": "Price momentum 6",
    "momentum_12": "Price momentum 12",
    "btc_trend_42": "BTC regime",
    "market_breadth_42": "Market breadth",
    "sector_breadth_12": "Sector breadth",
    "volatility_42": "Volatility",
    "rank_12": "Current Relative Strength rank",
}


def _finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _metrics(values):
    values = [float(value) for value in values if _finite(value) is not None]
    if not values:
        return {"count": 0, "mean": None, "median": None, "positive_rate": None}
    return {
        "count": len(values),
        "mean": float(statistics.fmean(values)),
        "median": float(statistics.median(values)),
        "positive_rate": float(sum(value > 0 for value in values) / len(values)),
    }


def _bucket(key, value):
    value = _finite(value)
    if value is None:
        return "missing"
    if key == "oi_change_7d_proxy":
        return "down_5pct_or_more" if value <= -0.05 else "flat_minus5_to_plus5" if value < 0.05 else "up_5pct_or_more"
    if key == "oi_z_30d_proxy":
        return "low_z_le_minus1" if value <= -1 else "normal_z" if value < 1 else "high_z_ge_plus1"
    if key == "volume_ratio_24":
        return "below_1x" if value < 1 else "1x_to_1.5x" if value < 1.5 else "expansion_ge_1.5x"
    if key == "funding_percentile_30d_proxy":
        return "low_pctl_le_25" if value <= 0.25 else "normal_pctl" if value < 0.75 else "high_pctl_ge_75"
    if key.startswith("momentum_"):
        return "negative" if value < 0 else "small_0_to_2pct" if value < 0.02 else "positive_ge_2pct"
    if key == "btc_trend_42":
        return "btc_negative" if value <= 0 else "btc_neutral_0_to_1pct" if value < 0.01 else "btc_positive_ge_1pct"
    if key in {"market_breadth_42", "sector_breadth_12"}:
        return "breadth_low_lt_25" if value < 0.25 else "breadth_mid_25_to_50" if value < 0.50 else "breadth_high_ge_50"
    if key == "volatility_42":
        return "vol_low_le_1pct" if value <= 0.01 else "vol_mid_1_to_2pct" if value < 0.02 else "vol_high_ge_2pct"
    if key == "rank_12":
        return "rank_6_to_10" if value <= 10 else "rank_11_to_20" if value <= 20 else "rank_21_plus"
    raise ValueError(f"unsupported factor: {key}")


def _attach_route30_labels(events):
    entries = {}
    for row in events:
        if row["event_kind"] == "route30_entry":
            entries.setdefault(row["coin"], []).append(row)
    for row in events:
        if row["event_kind"] != "preleader_candidate":
            continue
        future_entries = [
            candidate
            for candidate in entries.get(row["coin"], [])
            if 0 < candidate["bar_index"] - row["bar_index"] <= 6
        ]
        first = min(future_entries, key=lambda candidate: candidate["bar_index"], default=None)
        row["future_route30_entry_within_6"] = first is not None
        row["future_route30_entry_bar_distance"] = (
            first["bar_index"] - row["bar_index"] if first else None
        )
        row["future_route30_initial_failure"] = (
            first is not None and first.get("failure_class") == "initial_failure"
        )
    return events


def _summary(rows):
    result = {"events": len(rows), "horizons": {}}
    for horizon in HORIZONS:
        key = str(horizon)
        matched_delta = [
            row["future_residual_return"][key] - row["matched_control_residual"][key]
            for row in rows
            if row["future_residual_return"][key] is not None
            and row["matched_control_residual"][key] is not None
        ]
        result["horizons"][key] = {
            "top5_rate": sum(row["future_top5"][key] for row in rows) / len(rows) if rows else None,
            "top1_rate": sum(row["future_top1"][key] for row in rows) / len(rows) if rows else None,
            "residual_return": _metrics([row["future_residual_return"][key] for row in rows]),
            "matched_residual_excess": _metrics(matched_delta),
            "mfe": _metrics([row["future_mfe"][key] for row in rows]),
            "mae": _metrics([row["future_mae"][key] for row in rows]),
        }
    top5_times = [row["time_to_top5_bars"] for row in rows]
    top1_times = [row["time_to_top1_bars"] for row in rows]
    result["time_to_top5_bars"] = _metrics(top5_times)
    result["time_to_top1_bars"] = _metrics(top1_times)
    route_entries = [row for row in rows if row.get("future_route30_entry_within_6")]
    result["route30_entry_within_6_rate"] = len(route_entries) / len(rows) if rows else None
    result["initial_failure_rate_conditional_on_entry"] = (
        sum(row["future_route30_initial_failure"] for row in route_entries) / len(route_entries)
        if route_entries else None
    )
    return result


def _factor_report(rows, factor):
    buckets = {}
    for row in rows:
        bucket = _bucket(factor, row.get(factor) if not factor.startswith("momentum_") else row["momentum"].get(factor.split("_")[1]))
        buckets.setdefault(bucket, []).append(row)
    return {bucket: _summary(bucket_rows) for bucket, bucket_rows in sorted(buckets.items())}


def _decision(factor, reports):
    available = {
        split: {bucket: value for bucket, value in reports.get(split, {}).items() if bucket != "missing"}
        for split in ("discovery", "confirmation", "oos")
    }
    if factor == "sector_breadth_12" and not available["discovery"]:
        return "HOLD"
    if not available["discovery"] or not available["confirmation"]:
        return "HOLD"
    discovery_counts = sum(value["events"] for value in available["discovery"].values())
    confirmation_counts = sum(value["events"] for value in available["confirmation"].values())
    if discovery_counts < 100 or confirmation_counts < MIN_BIN_EVENTS:
        return "HOLD"
    # The inspected fixture cannot produce KEEP. NEXT means a narrow, single-
    # factor replay is justified by stable discovery/confirmation evidence;
    # it is not a promotion or a composite filter decision.
    def directional(split):
        values = [
            bucket["horizons"]["6"]["matched_residual_excess"]["mean"]
            for bucket in available[split].values()
            if bucket["events"] >= MIN_BIN_EVENTS
            and bucket["horizons"]["6"]["matched_residual_excess"]["mean"] is not None
        ]
        return values and max(values) > 0 and min(values) >= -0.002
    if directional("discovery") and directional("confirmation"):
        return "NEXT"
    if any(
        bucket["horizons"]["6"]["matched_residual_excess"]["mean"] is not None
        for split in available.values()
        for bucket in split.values()
    ):
        return "HOLD"
    return "DROP"


def run_study(input_path=DEFAULT_INPUT, output_path=DEFAULT_OUTPUT):
    artifact = json.loads(input_path.read_text(encoding="utf-8"))
    events = _attach_route30_labels(artifact.get("events") or [])
    rows = [row for row in events if row["event_kind"] == "preleader_candidate"]
    factors = {}
    for factor, label in FACTOR_LABELS.items():
        reports = {
            split: _factor_report([row for row in rows if row["split"] == split], factor)
            for split in ("discovery", "confirmation", "oos")
        }
        factors[factor] = {
            "label": label,
            "decision": _decision(factor, reports),
            "early_prediction_question": "Does the factor precede rank improvement?",
            "reports_by_split": reports,
        }
    result = {
        "schema_version": 1,
        "decision": "measurement_only",
        "execution_authorized": False,
        "input_artifact": str(input_path),
        "input_artifact_sha256": __import__("hashlib").sha256(input_path.read_bytes()).hexdigest(),
        "target_contract": {
            "population": "preleader_candidate only",
            "top5_and_top1": "future 12-bar rank <= 5 or == 1",
            "time_to_leader": "first bar from 1 through 6 with the target rank",
            "mfe_mae": "future high/low versus event close through each horizon",
            "initial_failure": "only conditional on a Route30 entry within 6 bars",
            "split": "chronological 60/20/20; known fixture OOS is diagnostic",
        },
        "event_counts": {
            "preleader": len(rows),
            "preleader_with_future_route30_entry": sum(row["future_route30_entry_within_6"] for row in rows),
            "preleader_with_future_initial_failure": sum(row["future_route30_initial_failure"] for row in rows),
        },
        "baseline_by_split": {
            split: _summary([row for row in rows if row["split"] == split])
            for split in ("discovery", "confirmation", "oos")
        },
        "factor_attribution": factors,
        "next_factor": None,
        "limitations": [
            "OI and funding remain cross-venue proxies, not direct capital-flow or Order Flow observations.",
            "Sector breadth is HOLD/unavailable unless a sector map is supplied to the upstream study.",
            "The known fixture OOS is diagnostic only and was not used for bucket thresholds or decisions.",
            "Factors are bucketed independently; no model, composite score, or interaction search is performed.",
            "Preleader events overlap across candidates and horizons; the six-bar per-coin cooldown reduces but does not eliminate dependence.",
        ],
    }
    eligible = [
        (factor, body)
        for factor, body in factors.items()
        if body["decision"] == "NEXT"
    ]
    if eligible:
        # Prefer a factor that has the largest confirmation matched excess at
        # 6 bars, using only the predeclared NEXT set; never inspect OOS here.
        result["next_factor"] = max(
            eligible,
            key=lambda item: max(
                (bucket["horizons"]["6"]["matched_residual_excess"]["mean"] or -1)
                for bucket in item[1]["reports_by_split"]["confirmation"].values()
                if bucket["events"] >= MIN_BIN_EVENTS
            ),
        )[0]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    result = run_study(args.input, args.output)
    print(json.dumps({
        "decision": result["decision"],
        "event_counts": result["event_counts"],
        "decisions": {key: value["decision"] for key, value in result["factor_attribution"].items()},
        "next_factor": result["next_factor"],
        "output": str(args.output),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

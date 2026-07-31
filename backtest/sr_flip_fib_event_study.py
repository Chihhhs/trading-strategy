"""Research-only event study for S/R Flip + Fibonacci Pullback.

Usage:
    python backtest/sr_flip_fib_event_study.py --data-path DATA --output REPORT
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from trading_strategy.backtest.sr_flip_fib import SRFlipFibConfig, config_dict, detect_events, normalize_bars


HORIZONS = (1, 3, 6, 12, 24)
VARIANTS = {
    "A_breakout": "breakout_index",
    "B_sr_retest": "retest_index",
    "C_fib_pullback": "fib_index",
    "D_sr_fib": "confluence_index",
    "E_sr_fib_confirmation": "confirmation_index",
}


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_fixture(data: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    coverage = {}
    for symbol, bars in data.items():
        normalized = normalize_bars(bars)
        gaps = [b["time"] - a["time"] for a, b in zip(normalized, normalized[1:]) if b["time"] - a["time"] != 3_600_000]
        coverage[symbol] = {"bars": len(normalized), "gaps": len(gaps), "first_time": normalized[0]["time"], "last_time": normalized[-1]["time"]}
    return {
        "symbols": len(data),
        "complete_schema": all(row["bars"] > 0 for row in coverage.values()),
        "strict_1h": all(row["gaps"] == 0 for row in coverage.values()),
        "coverage": coverage,
    }


def _signed(direction: str, value: float) -> float:
    return value if direction == "long" else -value


def _metrics(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "mean": None, "median": None, "p25": None, "p75": None, "sign_rate": None}
    ordered = sorted(values)
    percentile = lambda fraction: ordered[min(len(ordered) - 1, int((len(ordered) - 1) * fraction))]
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "p25": percentile(0.25),
        "p75": percentile(0.75),
        "sign_rate": sum(value > 0 for value in values) / len(values),
    }


def _bootstrap_ci(values_by_group: dict[tuple[str, str], list[float]], seed: int = 20260731, runs: int = 500) -> list[float] | None:
    groups = list(values_by_group.values())
    flat = [value for values in groups for value in values]
    if len(flat) < 10 or len(groups) < 3:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(runs):
        sample = [rng.choice(groups) for _ in groups]
        values = [value for group in sample for value in group]
        means.append(statistics.fmean(values))
    means.sort()
    return [means[int(0.025 * (len(means) - 1))], means[int(0.975 * (len(means) - 1))]]


def _variant_rows(events: list[dict[str, Any]], variant: str) -> list[dict[str, Any]]:
    field = VARIANTS[variant]
    return [event for event in events if event.get(field) is not None]


def _event_outcomes(event: dict[str, Any], bars: list[dict[str, Any]], horizon: int) -> dict[str, Any] | None:
    index = int(event["event_index_by_variant"])
    if index + horizon >= len(bars):
        return None
    entry = float(bars[index]["close"])
    direction = event["direction"]
    future = bars[index + 1 : index + horizon + 1]
    signed_return = _signed(direction, float(bars[index + horizon]["close"]) / entry - 1.0)
    highs = [float(bar["high"]) for bar in future]
    lows = [float(bar["low"]) for bar in future]
    mfe = _signed(direction, (max(highs) if direction == "long" else min(lows)) / entry - 1.0)
    mae = _signed(direction, (min(lows) if direction == "long" else max(highs)) / entry - 1.0)
    level = float(event["breakout_level"])
    crossed_back = any(low <= level for low in lows) if direction == "long" else any(high >= level for high in highs)
    stop = float(event["stop"])
    target = float(event["take_profit"])
    stop_first = target_first = False
    for bar in future:
        hit_stop = float(bar["low"]) <= stop if direction == "long" else float(bar["high"]) >= stop
        hit_target = float(bar["high"]) >= target if direction == "long" else float(bar["low"]) <= target
        if hit_stop:
            stop_first = True
            break
        if hit_target:
            target_first = True
            break
    return {
        "forward_return": signed_return,
        "mfe": mfe,
        "mae": mae,
        "continuation": signed_return > 0,
        "crossed_back": crossed_back,
        "stop_first": stop_first,
        "target_first": target_first,
        "one_r_before_stop": target_first or (stop_first and mfe >= float(event["risk"]) / entry),
        "two_r_before_stop": target_first,
    }


def build_report(data: dict[str, list[dict[str, Any]]], config: SRFlipFibConfig | None = None) -> dict[str, Any]:
    config = config or SRFlipFibConfig()
    fixture_qa = validate_fixture(data)
    events = []
    for symbol, bars in sorted(data.items()):
        events.extend(detect_events(symbol, bars, config))
    rows = []
    normalized_by_symbol = {symbol: normalize_bars(bars) for symbol, bars in data.items()}
    for variant in VARIANTS:
        for source in _variant_rows(events, variant):
            event_index = int(source[VARIANTS[variant]])
            row = dict(source)
            row["variant"] = variant
            row["event_index_by_variant"] = event_index
            row["event_time_by_variant"] = int(source["event_time"] if variant == "A_breakout" else normalized_by_symbol[source["symbol"]][event_index]["time"])
            rows.append(row)
    row_numbers = {id(row): number for number, row in enumerate(rows)}
    outcome_cache = {}
    for row_number, row in enumerate(rows):
        bars = normalized_by_symbol[row["symbol"]]
        for horizon in HORIZONS:
            outcome_cache[(row_number, horizon)] = _event_outcomes(row, bars, horizon)
    summaries = {}
    for variant in VARIANTS:
        variant_summary = {"events": len(_variant_rows(events, variant)), "horizons": {}, "by_direction": {}, "by_symbol": {}, "by_regime": {}, "by_volatility": {}}
        variant_rows = [row for row in rows if row["variant"] == variant]
        for horizon in HORIZONS:
            outcomes = []
            grouped = defaultdict(list)
            for row in variant_rows:
                row_number = row_numbers[id(row)]
                outcome = outcome_cache[(row_number, horizon)]
                if outcome is None:
                    continue
                outcomes.append((row, outcome))
                group = (row["symbol"], str(row["event_time_by_variant"])[:8])
                grouped[group].append(outcome["forward_return"])
            metrics = _metrics([outcome["forward_return"] for _, outcome in outcomes])
            metrics.update({
                "mfe": _metrics([outcome["mfe"] for _, outcome in outcomes]),
                "mae": _metrics([outcome["mae"] for _, outcome in outcomes]),
                "continuation_probability": sum(outcome["continuation"] for _, outcome in outcomes) / len(outcomes) if outcomes else None,
                "crossed_back_rate": sum(outcome["crossed_back"] for _, outcome in outcomes) / len(outcomes) if outcomes else None,
                "stop_first_rate": sum(outcome["stop_first"] for _, outcome in outcomes) / len(outcomes) if outcomes else None,
                "one_r_before_stop_rate": sum(outcome["one_r_before_stop"] for _, outcome in outcomes) / len(outcomes) if outcomes else None,
                "two_r_before_stop_rate": sum(outcome["two_r_before_stop"] for _, outcome in outcomes) / len(outcomes) if outcomes else None,
                "cluster_bootstrap_95ci": _bootstrap_ci(grouped),
            })
            variant_summary["horizons"][str(horizon)] = metrics
        for dimension, field in (("by_direction", "direction"), ("by_symbol", "symbol"), ("by_regime", "regime"), ("by_volatility", "volatility_bucket")):
            buckets = defaultdict(list)
            for row in variant_rows:
                buckets[row[field]].append(row)
            variant_summary[dimension] = {key: {"events": len(value), "horizons": {str(h): _metrics([outcome_cache[(row_numbers[id(item)], h)]["forward_return"] for item in value if outcome_cache[(row_numbers[id(item)], h)] is not None]) for h in HORIZONS}} for key, value in buckets.items()}
            summaries[variant] = variant_summary
    matched = defaultdict(lambda: defaultdict(list))
    for number, row in enumerate(rows):
        if row["variant"] != "A_breakout":
            continue
        bucket = (row["direction"], int(row["event_time_by_variant"]) // 86_400_000)
        for horizon in HORIZONS:
            outcome = outcome_cache[(number, horizon)]
            if outcome is not None:
                matched[(bucket, horizon)][row["symbol"]].append(outcome["forward_return"])
    for variant in VARIANTS:
        for horizon in HORIZONS:
            controls = []
            for row in rows:
                if row["variant"] != variant:
                    continue
                bucket = (row["direction"], int(row["event_time_by_variant"]) // 86_400_000)
                peer_values = [value for symbol, values in matched[(bucket, horizon)].items() if symbol != row["symbol"] for value in values]
                if peer_values:
                    controls.append(statistics.fmean(peer_values))
            summary = summaries[variant]["horizons"][str(horizon)]
            summary["timestamp_matched_control_mean"] = statistics.fmean(controls) if controls else None
            summary["delta_vs_timestamp_matched_control"] = (
                summary["mean"] - summary["timestamp_matched_control_mean"]
                if summary["mean"] is not None and summary["timestamp_matched_control_mean"] is not None else None
            )
    baseline = {str(horizon): summaries["A_breakout"]["horizons"][str(horizon)]["mean"] for horizon in HORIZONS}
    for variant, summary in summaries.items():
        summary["delta_vs_A_mean"] = {
            str(horizon): (summary["horizons"][str(horizon)]["mean"] - baseline[str(horizon)]
                           if summary["horizons"][str(horizon)]["mean"] is not None and baseline[str(horizon)] is not None else None)
            for horizon in HORIZONS
        }
    return {
        "research_only": True,
        "execution_authorized": False,
        "config": config_dict(config),
        "fixture_qa": fixture_qa,
        "event_counts": {variant: len(_variant_rows(events, variant)) for variant in VARIANTS},
        "events": rows,
        "summaries": summaries,
        "promotion_decision": "OOS_COMPLETED_RESEARCH_ONLY",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    path = Path(args.data_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("data file must contain a symbol -> bars mapping")
    report = build_report(data)
    report["data_path"] = str(path)
    report["data_fingerprint_sha256"] = _fingerprint(path)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"fixture_qa": report["fixture_qa"], "event_counts": report["event_counts"], "output": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

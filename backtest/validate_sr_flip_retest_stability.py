"""Research-only stability audit for the fixed S/R retest OOS trades."""

from __future__ import annotations

import argparse
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path


BOOTSTRAP_RUNS = 1000


def _metrics(trades, seed=20260731):
    values = [float(row["r"]) for row in trades]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    clusters = defaultdict(list)
    for trade in trades:
        clusters[(trade.get("symbol"), trade.get("period"))].append(float(trade["r"]))
    rng = random.Random(seed)
    boot_means = []
    groups = list(clusters.values())
    if len(groups) >= 3:
        for _ in range(BOOTSTRAP_RUNS):
            sample = [rng.choice(groups) for _ in groups]
            boot_means.append(statistics.fmean(value for group in sample for value in group))
    ordered = sorted(boot_means)
    return {
        "trade_count": len(values),
        "expectancy_r": statistics.fmean(values) if values else None,
        "expectancy_ci95": [ordered[int(0.025 * (len(ordered) - 1))], ordered[int(0.975 * (len(ordered) - 1))]] if ordered else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses else None,
        "win_rate": len(wins) / len(values) if values else None,
        "mfe_r": statistics.fmean(row["mfe_r"] for row in trades) if trades else None,
        "mae_r": statistics.fmean(row["mae_r"] for row in trades) if trades else None,
        "net_r": sum(values),
    }


def _breakdown(trades, field):
    buckets = defaultdict(list)
    for trade in trades:
        buckets[str(trade.get(field))].append(trade)
    return {key: _metrics(rows) for key, rows in sorted(buckets.items())}


def _global_non_overlapping(trades):
    selected = []
    active_until = -1
    for trade in sorted(trades, key=lambda row: (int(row["entry_index"]), row["symbol"])):
        entry = int(trade["entry_index"])
        exit_index = int(trade["exit_index"])
        if entry <= active_until:
            continue
        selected.append(trade)
        active_until = exit_index
    return selected


def _per_symbol_non_overlapping(trades):
    selected = []
    active_until = defaultdict(lambda: -1)
    for trade in sorted(trades, key=lambda row: (row["symbol"], int(row["entry_index"]))):
        entry = int(trade["entry_index"])
        if entry <= active_until[trade["symbol"]]:
            continue
        selected.append(trade)
        active_until[trade["symbol"]] = int(trade["exit_index"])
    return selected


def _concentration(trades):
    by_symbol = defaultdict(float)
    by_month = defaultdict(float)
    for trade in trades:
        by_symbol[trade["symbol"]] += float(trade["r"])
        by_month[trade["period"]] += float(trade["r"])
    positive_symbol = sum(value for value in by_symbol.values() if value > 0)
    positive_month = sum(value for value in by_month.values() if value > 0)
    top_symbol = max(by_symbol.items(), key=lambda item: item[1], default=(None, 0.0))
    top_month = max(by_month.items(), key=lambda item: item[1], default=(None, 0.0))
    return {
        "best_symbol": top_symbol[0],
        "best_symbol_net_r": top_symbol[1],
        "best_symbol_share_of_positive_r": top_symbol[1] / positive_symbol if positive_symbol > 0 else None,
        "best_month": top_month[0],
        "best_month_net_r": top_month[1],
        "best_month_share_of_positive_r": top_month[1] / positive_month if positive_month > 0 else None,
    }


def _scenario(trades):
    return {
        "metrics": _metrics(trades),
        "by_direction": _breakdown(trades, "direction"),
        "by_symbol": _breakdown(trades, "symbol"),
        "by_regime": _breakdown(trades, "regime"),
        "by_month": _breakdown(trades, "period"),
        "concentration": _concentration(trades),
    }


def build_report(attribution):
    base = list(attribution["groups_existing_execution_model"]["retest_all"]["trades"])
    best_symbol = _concentration(base)["best_symbol"]
    scenarios = {
        "base_oos": base,
        "remove_2026_06": [row for row in base if row.get("period") != "2026-06"],
        "remove_best_symbol": [row for row in base if row.get("symbol") != best_symbol],
        "non_overlapping": _per_symbol_non_overlapping(base),
        "global_portfolio_non_overlapping_diagnostic": _global_non_overlapping(base),
    }
    report = {
        "research_only": True,
        "execution_authorized": False,
        "source": "sr_flip_fib_attribution_oos.groups_existing_execution_model.retest_all",
        "fixed_parameters": attribution["parameters"],
        "fixed_execution_model": attribution["execution_model"],
        "best_symbol_definition": "highest net R in base OOS sample",
        "best_symbol_removed": best_symbol,
        "scenarios": {name: _scenario(rows) for name, rows in scenarios.items()},
        "decision": "INCONCLUSIVE_DUE_TO_SAMPLE",
    }
    base_metrics = report["scenarios"]["base_oos"]["metrics"]
    remove_month = report["scenarios"]["remove_2026_06"]["metrics"]
    remove_symbol = report["scenarios"]["remove_best_symbol"]["metrics"]
    non_overlap = report["scenarios"]["non_overlapping"]["metrics"]
    if base_metrics["trade_count"] < 100 or non_overlap["trade_count"] < 50:
        report["decision"] = "INCONCLUSIVE_DUE_TO_SAMPLE"
    elif base_metrics["expectancy_r"] is not None and base_metrics["expectancy_r"] <= 0 and base_metrics["expectancy_ci95"] and base_metrics["expectancy_ci95"][1] <= 0:
        report["decision"] = "SR_RETEST_HAS_NO_EDGE"
    elif any(row["expectancy_r"] is not None and row["expectancy_r"] <= 0 for row in (remove_month, remove_symbol, non_overlap)):
        report["decision"] = "SR_RETEST_EDGE_IS_CONCENTRATED"
    elif all(row["expectancy_r"] is not None and row["expectancy_r"] > 0 for row in (base_metrics, remove_month, remove_symbol, non_overlap)):
        report["decision"] = "SR_RETEST_EDGE_IS_ROBUST"
    else:
        report["decision"] = "INCONCLUSIVE_DUE_TO_SAMPLE"
    return report


def render_summary(report):
    lines = ["# S/R Flip Retest OOS Stability Audit", "", "Research-only. Fixed event definition, execution model, fees/slippage, stop/TP and OOS split.", "", f"Best symbol removed: `{report['best_symbol_removed']}`", ""]
    for name, scenario in report["scenarios"].items():
        metric = scenario["metrics"]
        lines.extend([
            f"## {name}",
            f"- trade count: {metric['trade_count']}",
            f"- expectancy R: {metric['expectancy_r']} (95% CI {metric['expectancy_ci95']})",
            f"- profit factor: {metric['profit_factor']}",
            f"- win rate: {metric['win_rate']}",
            f"- MFE/MAE: {metric['mfe_r']} / {metric['mae_r']}",
            f"- net R: {metric['net_r']}",
            f"- concentration: {scenario['concentration']}",
            "",
        ])
    base = report["scenarios"]["base_oos"]
    lines.append("## Base OOS breakdown")
    for field in ("by_direction", "by_regime", "by_month"):
        lines.append(f"### {field}")
        for key, value in base[field].items():
            lines.append(f"- {key}: n={value['trade_count']}, expectancy={value['expectancy_r']}, PF={value['profit_factor']}, net R={value['net_r']}")
    lines.append("")
    lines.append(f"Decision: `{report['decision']}`")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--summary-output", required=True)
    args = parser.parse_args(argv)
    attribution = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = build_report(attribution)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    Path(args.summary_output).write_text(render_summary(report), encoding="utf-8")
    print(json.dumps({"decision": report["decision"], "best_symbol": report["best_symbol_removed"], "scenarios": {key: value["metrics"] for key, value in report["scenarios"].items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

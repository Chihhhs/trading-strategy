"""Research-only continuous retracement-depth analysis."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path


METRICS = ("r", "mfe_r", "mae_r", "hit_1r", "hit_2r", "entry_delay_from_breakout", "risk_pct", "holding_bars")
THRESHOLDS = (0.382, 0.5, 0.618)
BOOTSTRAP_RUNS = 1000


def _rank(values):
    ordered = sorted((value, index) for index, value in enumerate(values))
    ranks = [0.0] * len(values)
    cursor = 0
    while cursor < len(ordered):
        end = cursor + 1
        while end < len(ordered) and ordered[end][0] == ordered[cursor][0]:
            end += 1
        rank = (cursor + end - 1) / 2.0 + 1.0
        for _, index in ordered[cursor:end]:
            ranks[index] = rank
        cursor = end
    return ranks


def _pearson(xs, ys):
    if len(xs) < 3:
        return None
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(ys)
    numerator = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    denominator = math.sqrt(sum((x - mean_x) ** 2 for x in xs) * sum((y - mean_y) ** 2 for y in ys))
    return numerator / denominator if denominator else None


def _spearman(xs, ys):
    return _pearson(_rank(xs), _rank(ys))


def _ci(values):
    if not values:
        return None
    values = sorted(values)
    return [values[int(0.025 * (len(values) - 1))], values[int(0.975 * (len(values) - 1))]]


def _clusters(trades):
    grouped = defaultdict(list)
    for trade in trades:
        grouped[(trade.get("symbol"), trade.get("period"))].append(trade)
    return list(grouped.values())


def _correlation_with_ci(trades, metric, seed=20260731):
    pairs = [(float(row["retracement_depth"]), float(row[metric])) for row in trades if row.get("retracement_depth") is not None and row.get(metric) is not None]
    if len(pairs) < 10:
        return {"n": len(pairs), "pearson": None, "spearman": None, "pearson_ci95": None, "spearman_ci95": None}
    xs, ys = zip(*pairs)
    rng = random.Random(seed)
    cluster_rows = _clusters([row for row in trades if row.get("retracement_depth") is not None and row.get(metric) is not None])
    pearson_values, spearman_values = [], []
    if len(cluster_rows) >= 3:
        for _ in range(BOOTSTRAP_RUNS):
            sample = [rng.choice(cluster_rows) for _ in cluster_rows]
            sample = [row for cluster in sample for row in cluster]
            sx = [float(row["retracement_depth"]) for row in sample]
            sy = [float(row[metric]) for row in sample]
            pearson_values.append(_pearson(sx, sy))
            spearman_values.append(_spearman(sx, sy))
    return {"n": len(pairs), "pearson": _pearson(xs, ys), "spearman": _spearman(xs, ys), "pearson_ci95": _ci([value for value in pearson_values if value is not None]), "spearman_ci95": _ci([value for value in spearman_values if value is not None])}


def _summary(trades):
    values = [float(row["r"]) for row in trades]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    return {
        "trade_count": len(values),
        "expectancy_r": statistics.fmean(values) if values else None,
        "median_r": statistics.median(values) if values else None,
        "win_rate": len(wins) / len(values) if values else None,
        "profit_factor": sum(wins) / abs(sum(losses)) if losses else None,
        "mfe_r": statistics.fmean(row["mfe_r"] for row in trades) if trades else None,
        "mae_r": statistics.fmean(row["mae_r"] for row in trades) if trades else None,
        "one_r_hit_rate": statistics.fmean(bool(row["hit_1r"]) for row in trades) if trades else None,
        "two_r_hit_rate": statistics.fmean(bool(row["hit_2r"]) for row in trades) if trades else None,
        "entry_delay": statistics.fmean(row["entry_delay_from_breakout"] for row in trades) if trades else None,
        "stop_distance": statistics.fmean(row["risk_pct"] for row in trades) if trades else None,
        "holding_time_bars": statistics.fmean(row["holding_bars"] for row in trades) if trades else None,
    }


def _bucket_label(depth):
    lower = math.floor(depth / 0.05) * 0.05
    return f"{lower:.2f}-{lower + 0.05:.2f}"


def _bucket_stats(trades):
    buckets = defaultdict(list)
    for trade in trades:
        buckets[_bucket_label(float(trade["retracement_depth"]))].append(trade)
    return {label: _summary(rows) for label, rows in sorted(buckets.items(), key=lambda item: float(item[0].split("-")[0]))}


def _cdf(trades):
    depths = sorted(float(row["retracement_depth"]) for row in trades)
    return [{"depth": depth, "cdf": (index + 1) / len(depths)} for index, depth in enumerate(depths)]


def _threshold_checks(trades):
    output = {}
    for threshold in THRESHOLDS:
        below = [row for row in trades if float(row["retracement_depth"]) <= threshold]
        above = [row for row in trades if float(row["retracement_depth"]) > threshold]
        output[str(threshold)] = {"below_or_equal": _summary(below), "above": _summary(above), "expectancy_difference_above_minus_below": (_summary(above)["expectancy_r"] - _summary(below)["expectancy_r"] if below and above else None)}
    return output


def _quadratic_fit(trades, metric):
    rows = [(float(row["retracement_depth"]), float(row[metric])) for row in trades if row.get(metric) is not None]
    if len(rows) < 10:
        return {"n": len(rows), "linear_slope": None, "quadratic_coefficient": None}
    # Fixed OLS: y = beta0 + beta1*depth + beta2*depth^2.
    matrix = [[0.0] * 3 for _ in range(3)]
    vector = [0.0] * 3
    for x, y in rows:
        basis = [1.0, x, x * x]
        for i in range(3):
            vector[i] += basis[i] * y
            for j in range(3):
                matrix[i][j] += basis[i] * basis[j]
    for pivot in range(3):
        best = max(range(pivot, 3), key=lambda row: abs(matrix[row][pivot]))
        matrix[pivot], matrix[best] = matrix[best], matrix[pivot]
        vector[pivot], vector[best] = vector[best], vector[pivot]
        if abs(matrix[pivot][pivot]) < 1e-12:
            return {"n": len(rows), "linear_slope": None, "quadratic_coefficient": None}
        divisor = matrix[pivot][pivot]
        matrix[pivot] = [value / divisor for value in matrix[pivot]]
        vector[pivot] /= divisor
        for row in range(3):
            if row == pivot:
                continue
            factor = matrix[row][pivot]
            matrix[row] = [matrix[row][column] - factor * matrix[pivot][column] for column in range(3)]
            vector[row] -= factor * vector[pivot]
    return {"n": len(rows), "intercept": vector[0], "linear_slope": vector[1], "quadratic_coefficient": vector[2]}


def _stratified(trades, field):
    grouped = defaultdict(list)
    for trade in trades:
        grouped[str(trade.get(field))].append(trade)
    return {key: {"summary": _summary(rows), "correlations": {metric: _correlation_with_ci(rows, metric) for metric in ("r", "mfe_r", "mae_r")}} for key, rows in sorted(grouped.items())}


def _decision(trades, correlations, quadratic, threshold_checks):
    if len(trades) < 100:
        return "INCONCLUSIVE_DUE_TO_SAMPLE"
    r_corr = correlations["r"]
    q = quadratic["r"]
    negative_monotonic = all(
        correlations[metric]["pearson"] is not None and correlations[metric]["spearman"] is not None
        and correlations[metric]["pearson"] < 0 and correlations[metric]["spearman"] < 0
        and correlations[metric]["pearson_ci95"] is not None and correlations[metric]["pearson_ci95"][1] < 0
        and correlations[metric]["spearman_ci95"] is not None and correlations[metric]["spearman_ci95"][1] < 0
        for metric in ("r", "mfe_r", "mae_r")
    )
    nonlinear = q.get("quadratic_coefficient") is not None and abs(q["quadratic_coefficient"]) > 0.5
    fixed_threshold_effects = [row["expectancy_difference_above_minus_below"] for row in threshold_checks.values() if row["expectancy_difference_above_minus_below"] is not None]
    if negative_monotonic:
        return "DEPTH_HAS_NEGATIVE_MONOTONIC_EFFECT"
    if nonlinear and fixed_threshold_effects and max(fixed_threshold_effects) > 0 and min(fixed_threshold_effects) < 0:
        return "DEPTH_HAS_NONLINEAR_EFFECT"
    if r_corr["pearson_ci95"] is not None and r_corr["spearman_ci95"] is not None:
        return "NO_MEANINGFUL_RELATIONSHIP"
    return "INCONCLUSIVE_DUE_TO_SAMPLE"


def build_report(attribution_report):
    trades = list(attribution_report["groups_existing_execution_model"]["retest_all"]["trades"])
    for trade in trades:
        trade["holding_bars"] = int(trade["exit_index"]) - int(trade["entry_index"])
    correlations = {metric: _correlation_with_ci(trades, metric) for metric in METRICS}
    quadratic = {metric: _quadratic_fit(trades, metric) for metric in ("r", "mfe_r", "mae_r")}
    thresholds = _threshold_checks(trades)
    report = {
        "research_only": True,
        "execution_authorized": False,
        "source": "sr_flip_fib_attribution_oos.groups_existing_execution_model.retest_all",
        "oos_only": True,
        "fixed_parameters": attribution_report["parameters"],
        "fixed_execution_model": attribution_report["execution_model"],
        "trade_count": len(trades),
        "depth_distribution": {"count": len(trades), "cdf": _cdf(trades), "summary": _summary(trades)},
        "bucket_width": 0.05,
        "bucket_stats": _bucket_stats(trades),
        "correlations": correlations,
        "quadratic_checks": quadratic,
        "fixed_threshold_checks": thresholds,
        "by_direction": _stratified(trades, "direction"),
        "by_symbol": _stratified(trades, "symbol"),
        "by_regime": _stratified(trades, "regime"),
        "by_month": _stratified(trades, "period"),
        "decision": _decision(trades, correlations, quadratic, thresholds),
        "trades": trades,
    }
    return report


def write_plots(report, output_dir):
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        return _write_svg_plots(report, output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    trades = report["trades"]
    depth = [row["retracement_depth"] for row in trades]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4), sharex=True)
    for axis, metric, label in zip(axes, ("r", "mfe_r", "mae_r"), ("Expectancy R", "MFE R", "MAE R")):
        axis.scatter(depth, [row[metric] for row in trades], s=8, alpha=0.25)
        bucket_x, bucket_y = [], []
        for bucket, summary in report["bucket_stats"].items():
            if summary["trade_count"]:
                lower, upper = map(float, bucket.split("-"))
                bucket_x.append((lower + upper) / 2)
                bucket_y.append(summary[metric])
        axis.plot(bucket_x, bucket_y, color="crimson", marker="o", linewidth=1.5)
        axis.set_title(label)
        axis.set_xlabel("Retracement depth")
        axis.grid(alpha=0.2)
    fig.tight_layout()
    relationship = output_dir / "sr_flip_fib_depth_relationship.png"
    fig.savefig(relationship, dpi=150)
    plt.close(fig)
    sorted_depth = sorted(depth)
    fig, axis = plt.subplots(figsize=(7, 4))
    axis.plot(sorted_depth, [(index + 1) / len(sorted_depth) for index in range(len(sorted_depth))])
    axis.set_xlabel("Retracement depth")
    axis.set_ylabel("CDF")
    axis.grid(alpha=0.2)
    fig.tight_layout()
    cdf_path = output_dir / "sr_flip_fib_depth_cdf.png"
    fig.savefig(cdf_path, dpi=150)
    plt.close(fig)
    return {"status": "created", "relationship_plot": str(relationship), "cdf_plot": str(cdf_path)}


def _svg_polyline(points, color, width=2):
    return f'<polyline fill="none" stroke="{color}" stroke-width="{width}" points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in points) + '" />'


def _write_svg_plots(report, output_dir):
    output_dir.mkdir(parents=True, exist_ok=True)
    trades = report["trades"]
    depths = [float(row["retracement_depth"]) for row in trades]
    xmin, xmax = min(depths), max(depths)
    width, height = 900, 320
    def xmap(value): return 55 + (value - xmin) / max(xmax - xmin, 1e-9) * 820
    panels = []
    for metric, title in (("r", "Expectancy R"), ("mfe_r", "MFE R"), ("mae_r", "MAE R")):
        values = [float(row[metric]) for row in trades]
        ymin, ymax = min(values), max(values)
        def ymap(value): return 275 - (value - ymin) / max(ymax - ymin, 1e-9) * 230
        dots = " ".join(f'<circle cx="{xmap(row["retracement_depth"]):.1f}" cy="{ymap(row[metric]):.1f}" r="2" fill="#5577aa" opacity="0.28" />' for row in trades)
        bucket_points = []
        summary_field = {"r": "expectancy_r", "mfe_r": "mfe_r", "mae_r": "mae_r"}[metric]
        for bucket, summary in report["bucket_stats"].items():
            if summary["trade_count"]:
                lower, upper = map(float, bucket.split("-"))
                bucket_points.append((xmap((lower + upper) / 2), ymap(summary[summary_field])))
        panels.append(f'<g><text x="55" y="22" font-size="16">{title}</text><line x1="55" y1="275" x2="875" y2="275" stroke="#999" />{dots}{_svg_polyline(bucket_points, "#cc3344", 2)}</g>')
    relationship = output_dir / "sr_flip_fib_depth_relationship.svg"
    relationship.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}"><rect width="100%" height="100%" fill="white" />{"".join(panels)}<text x="55" y="310" font-size="12">Retracement depth (blue: trades, red: fixed 0.05 bucket mean)</text></svg>', encoding="utf-8")
    sorted_depth = sorted(depths)
    cdf_points = [(xmap(depth), 275 - (index + 1) / len(sorted_depth) * 230) for index, depth in enumerate(sorted_depth)]
    cdf_path = output_dir / "sr_flip_fib_depth_cdf.svg"
    cdf_path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="700" height="320"><rect width="100%" height="100%" fill="white" /><text x="55" y="22" font-size="16">Retracement depth CDF</text><line x1="55" y1="275" x2="675" y2="275" stroke="#999" />{_svg_polyline([(55 + (depth - xmin) / max(xmax - xmin, 1e-9) * 620, 275 - (index + 1) / len(sorted_depth) * 230) for index, depth in enumerate(sorted_depth)], "#2255aa", 2)}<text x="55" y="310" font-size="12">Retracement depth</text></svg>', encoding="utf-8")
    return {"status": "created_svg_fallback", "relationship_plot": str(relationship), "cdf_plot": str(cdf_path)}


def render_summary(report):
    summary = report["depth_distribution"]["summary"]
    corr = report["correlations"]
    lines = ["# Retracement Depth Continuous OOS Analysis", "", "Research-only. Existing event definition, costs, stop/TP and Final OOS execution model were reused.", "", f"Trade count: {report['trade_count']}", f"Depth distribution: {summary}", "", "## Correlations", ""]
    for metric in METRICS:
        row = corr[metric]
        lines.append(f"- {metric}: Pearson={row['pearson']} CI={row['pearson_ci95']}; Spearman={row['spearman']} CI={row['spearman_ci95']}")
    lines.extend(["", "## Nonlinearity and fixed thresholds", "", f"- quadratic checks: {report['quadratic_checks']}", f"- thresholds: {report['fixed_threshold_checks']}", "", f"Decision: `{report['decision']}`", ""])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--summary-output", required=True)
    parser.add_argument("--plot-dir", required=True)
    args = parser.parse_args(argv)
    attribution = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = build_report(attribution)
    report["plots"] = write_plots(report, Path(args.plot_dir))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2), encoding="utf-8")
    Path(args.summary_output).write_text(render_summary(report), encoding="utf-8")
    print(json.dumps({"decision": report["decision"], "trade_count": report["trade_count"], "correlations": {key: {"pearson": value["pearson"], "spearman": value["spearman"]} for key, value in report["correlations"].items()}, "plots": report["plots"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

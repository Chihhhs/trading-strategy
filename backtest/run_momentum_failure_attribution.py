#!/usr/bin/env python3
"""Run the pre-registered failure-attribution replay for 4h momentum."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median, pstdev
import sys


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.independent_lab import (
    _aligned_closes,
    _aligned_funding,
    load_fixture,
    load_funding_fixture,
)
from trading_strategy.backtest.overlapping_momentum import OverlappingMomentumBacktester
from trading_strategy.experiments import load_experiment


FOLD_BARS = 720
HOLDOUT_BARS = 720
HORIZONS = (6, 24)
BARS_PER_YEAR = 2190.0


def _tercile(values):
    ordered = sorted(value for value in values.values() if isinstance(value, (int, float)))
    low = ordered[round(len(ordered) / 3)]
    high = ordered[round(len(ordered) * 2 / 3)]

    def label(value):
        if value <= low:
            return "low"
        if value > high:
            return "high"
        return "medium"

    return {key: label(value) for key, value in values.items()}, {"low_max_or_equal": low, "high_above": high}


def _dataset_features(data):
    timestamps, closes = _aligned_closes(data)
    returns = {
        coin: [
            values[index] / values[index - 1] - 1.0
            for index in range(1, len(values))
        ]
        for coin, values in closes.items()
    }
    market_returns = [
        mean(returns[coin][index] for coin in returns)
        for index in range(len(next(iter(returns.values()))))
    ]
    market_variance = pstdev(market_returns) ** 2
    volatility = {
        coin: pstdev(rows) * (BARS_PER_YEAR ** 0.5) * 100.0
        for coin, rows in returns.items()
    }
    beta = {}
    correlation_proxy = {}
    for coin, rows in returns.items():
        covariance = sum((row * market) for row, market in zip(rows, market_returns)) / len(rows)
        beta[coin] = covariance / market_variance if market_variance else 0.0
        others = [other for other in returns if other != coin]
        coin_mean = mean(rows)
        coin_denominator = (sum((value - coin_mean) ** 2 for value in rows) / (len(rows) - 1)) ** 0.5
        correlations = []
        for other in others:
            other_rows = returns[other]
            other_mean = mean(other_rows)
            other_denominator = (
                sum((value - other_mean) ** 2 for value in other_rows) / (len(other_rows) - 1)
            ) ** 0.5
            numerator = sum((a - coin_mean) * (b - other_mean) for a, b in zip(rows, other_rows))
            denominator = (len(rows) - 1) * coin_denominator * other_denominator
            correlations.append(numerator / denominator if denominator else 0.0)
        correlation_proxy[coin] = mean(correlations)
    volumes = {}
    for coin, bars in data.items():
        aligned_volumes = []
        by_time = {int(row["time"]): row for row in bars}
        for timestamp in timestamps:
            row = by_time.get(timestamp)
            if row:
                aligned_volumes.append(float(row["volume"]) * float(row["close"]))
        volumes[coin] = median(aligned_volumes) * 6.0
    return timestamps, closes, volatility, beta, correlation_proxy, volumes


def _forward_outcomes(closes, funding, event, horizon):
    index = event["index"]
    end_index = index + horizon
    if end_index >= len(next(iter(closes.values()))):
        return None
    price_return = sum(
        event["weights"].get(coin, 0.0)
        * (closes[coin][end_index] / closes[coin][index] - 1.0)
        for coin in closes
    )
    benchmark_return = mean(
        closes[coin][end_index] / closes[coin][index] - 1.0 for coin in closes
    )
    funding_return = -sum(
        event["weights"].get(coin, 0.0)
        * sum(funding[coin][position] for position in range(index + 1, end_index + 1))
        for coin in closes
    )
    entry_cost = event["turnover_notional"] * 6.5 / 10_000.0
    return {
        "horizon_bars": horizon,
        "rank_spread_price_return": price_return,
        "benchmark_price_return": benchmark_return,
        "excess_price_return": price_return - benchmark_return,
        "funding_return": funding_return,
        "fee_adjusted_return": price_return + funding_return - entry_cost,
    }


def _aggregate_rows(rows, dimensions):
    grouped = {}
    for row in rows:
        key = tuple(row.get(dimension) for dimension in dimensions)
        target = grouped.setdefault(
            key,
            {
                "events": 0,
                "net_pnl": 0.0,
                "price_pnl": 0.0,
                "funding_pnl": 0.0,
                "rank_spread_price_return": 0.0,
                "excess_price_return": 0.0,
                "fee_adjusted_return": 0.0,
            },
        )
        target["events"] += 1
        target["net_pnl"] += row.get("net_pnl", 0.0)
        target["price_pnl"] += row.get("price_pnl", 0.0)
        target["funding_pnl"] += row.get("funding_pnl", 0.0)
        for field in ("rank_spread_price_return", "excess_price_return", "fee_adjusted_return"):
            target[field] += float(row.get(field, 0.0))
    return [
        dict(zip(dimensions, key), **value)
        for key, value in sorted(grouped.items(), key=lambda item: tuple(str(part) for part in item[0]))
    ]


def _replay_dataset(name, fixture_path, funding_path, experiment_path, *, liquidity_buckets, volatility_buckets, beta_buckets):
    spec = load_experiment(experiment_path)
    fixture = load_fixture(fixture_path)
    data = {coin.upper(): bars for coin, bars in fixture["data"].items()}
    funding_raw = {
        coin.upper(): rows for coin, rows in load_funding_fixture(funding_path).items()
    }
    timestamps, closes, volatility, beta, correlations, volumes = _dataset_features(data)
    funding = _aligned_funding(timestamps, closes, funding_raw)
    development_end = len(timestamps) - HOLDOUT_BARS
    warmup = spec.strategy.parameters.lookback_bars + (
        spec.strategy.parameters.overlap_cohorts - 1
    ) * spec.strategy.parameters.cohort_spacing_bars
    starts = list(range(warmup + 1, development_end - FOLD_BARS + 1, FOLD_BARS))[-5:]
    segments = [(f"{name}_fold_{number}", start, start + FOLD_BARS) for number, start in enumerate(starts, 1)]
    segments.append((f"{name}_locked_holdout", development_end, len(timestamps)))

    backtester = OverlappingMomentumBacktester(
        fee_bps=spec.costs.fee_bps,
        slippage_bps=spec.costs.slippage_bps,
        parameters=spec.strategy.parameters,
        funding_data=funding_raw,
    )
    segment_results = []
    attribution_rows = []
    event_studies = []
    for segment_name, start_index, end_index in segments:
        events = []
        result = backtester.run_fixed_unit_segment(
            data,
            start_index=start_index,
            end_index=end_index,
            event_sink=events.append,
        )
        compact_result = {
            key: value for key, value in result.items() if key not in {"state", "coin_contributions"}
        }
        compact_result["segment"] = segment_name
        compact_result["start_timestamp"] = timestamps[start_index]
        compact_result["end_timestamp_exclusive"] = timestamps[end_index - 1]
        compact_result["coin_contributions"] = result["coin_contributions"]
        segment_results.append(compact_result)

        position_events = [event for event in events if event["kind"] in {"open", "rebalance"}]
        for order, event in enumerate(position_events):
            next_event = position_events[order + 1] if order + 1 < len(position_events) else None
            end_position = next_event["index"] if next_event else end_index - 1
            for coin, weight in event["weights"].items():
                quantity = abs(event["positions"].get(coin, 0.0))
                for position in range(event["index"], max(end_position, event["index"] + 1)):
                    previous_close = closes[coin][position - 1]
                    price_change = quantity * (closes[coin][position] - previous_close)
                    funding_pnl = -quantity * closes[coin][position] * funding[coin][position]
                    attribution_rows.append(
                        {
                            "dataset": name,
                            "segment": segment_name,
                            "coin": coin,
                            "liquidity_bucket": liquidity_buckets[coin],
                            "volatility_bucket": volatility_buckets[coin],
                            "beta_bucket": beta_buckets[coin],
                            "correlation_bucket": "high" if correlations[coin] >= median(correlations.values()) else "low",
                            "funding_sign": (
                                "positive" if funding[coin][position] > 0
                                else "negative" if funding[coin][position] < 0
                                else "zero"
                            ),
                            "side": "long" if weight > 0 else "short",
                            "price_pnl": price_change,
                            "funding_pnl": funding_pnl,
                            "net_pnl": price_change + funding_pnl,
                        }
                    )
            for horizon in HORIZONS:
                outcome = _forward_outcomes(closes, funding, event, horizon)
                if outcome is None:
                    continue
                event_studies.append(
                    {
                        "dataset": name,
                        "segment": segment_name,
                        "timestamp": event["timestamp"],
                        **outcome,
                    }
                )

    return {
        "dataset": name,
        "fixture": str(fixture_path),
        "funding_fixture": str(funding_path),
        "coins": sorted(closes),
        "bars": len(timestamps),
        "development_starts": starts,
        "feature_definitions": {
            "liquidity": "median 4h quote-volume notional multiplied by six",
            "volatility": "annualized standard deviation of 4h close returns",
            "beta": "covariance with equal-weight universe divided by market variance",
            "buckets": "global terciles across both datasets",
        },
        "bucket_boundaries": {
            "median_daily_notional": volumes,
            "annualized_volatility_pct": volatility,
            "market_beta": beta,
            "mean_pairwise_correlation": correlations,
        },
        "segments": segment_results,
    }, attribution_rows, event_studies


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-fixture", type=Path, default=ROOT / "data/clean_room/hyperliquid_4h_current.json")
    parser.add_argument("--original-funding", type=Path, default=ROOT / "data/clean_room/hyperliquid_4h_funding.json")
    parser.add_argument("--unseen-fixture", type=Path, required=True)
    parser.add_argument("--unseen-funding", type=Path, required=True)
    parser.add_argument("--experiment", type=Path, default=ROOT / "experiments/edge_alpha_20coin_momentum.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data/research_artifacts/cross_sectional_momentum_failure_attribution_replay.json")
    args = parser.parse_args(argv)

    datasets = []
    all_attribution = []
    all_event_studies = []
    feature_sets = {}
    for name, fixture, funding in (
        ("original", args.original_fixture, args.original_funding),
        ("unseen", args.unseen_fixture, args.unseen_funding),
    ):
        data = load_fixture(fixture)["data"]
        _, closes, volatility, beta, correlations, volumes = _dataset_features({
            coin.upper(): bars for coin, bars in data.items()
        })
        feature_sets[name] = {"volumes": volumes, "volatility": volatility, "beta": beta}

    liquidity_bucket_map, liquidity_bounds = _tercile({
        key: value for features in feature_sets.values() for key, value in features["volumes"].items()
    })
    volatility_bucket_map, volatility_bounds = _tercile({
        key: value for features in feature_sets.values() for key, value in features["volatility"].items()
    })
    beta_bucket_map, beta_bounds = _tercile({
        key: value for features in feature_sets.values() for key, value in features["beta"].items()
    })

    for name, fixture, funding in (
        ("original", args.original_fixture, args.original_funding),
        ("unseen", args.unseen_fixture, args.unseen_funding),
    ):
        payload, attribution, event_studies = _replay_dataset(
            name,
            fixture,
            funding,
            args.experiment,
            liquidity_buckets=liquidity_bucket_map,
            volatility_buckets=volatility_bucket_map,
            beta_buckets=beta_bucket_map,
        )
        datasets.append(payload)
        all_attribution.extend(attribution)
        all_event_studies.extend(event_studies)

    dimensions = ["dataset", "segment", "side", "coin", "liquidity_bucket", "volatility_bucket", "beta_bucket", "funding_sign"]
    event_dimensions = ["dataset", "segment", "horizon_bars"]
    report = {
        "schema_version": 1,
        "research_id": "cross_sectional_momentum_failure_attribution_diagnostic",
        "execution_authorized": False,
        "scope": "diagnostic_only_no_parameter_search_no_paper_live_wiring",
        "contract": {
            "lookback_bars": 84,
            "rebalance_bars": 6,
            "top_n": 3,
            "overlap_cohorts": 7,
            "cohort_spacing_bars": 6,
            "fee_bps": 4.5,
            "slippage_bps": 2.0,
            "development_folds": 5,
            "fold_bars": FOLD_BARS,
            "locked_holdout_bars": HOLDOUT_BARS,
        },
        "datasets": datasets,
        "global_bucket_boundaries": {
            "median_daily_notional": liquidity_bounds,
            "annualized_volatility_pct": volatility_bounds,
            "market_beta": beta_bounds,
        },
        "attribution_by_cell": _aggregate_rows(all_attribution, dimensions),
        "event_study_by_dataset_segment_horizon": _aggregate_rows(all_event_studies, event_dimensions),
        "decision_rule": "Explain only. A favorable subset does not authorize tuning, promotion, paper wiring, live wiring, or orders.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "datasets": len(datasets)}, sort_keys=True))


if __name__ == "__main__":
    main()

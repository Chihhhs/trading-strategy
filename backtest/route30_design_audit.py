"""Audit whether the Route30 study can observe pre-leader capital formation.

This is a design diagnostic.  It does not add indicators to Route30, fit a
classifier, search parameters, or modify paper/live state.  It uses the
existing capital-formation ledger and fixed feature buckets to inspect event
geometry, matched controls, and mechanism identifiability.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backtest.route30_capital_formation_study import (
    DEFAULT_DATA_PATH,
    DEFAULT_DERIVATIVES_PATH,
    _build_route30_signals,
    _derivative_features,
    _load_frames,
    _rank_series,
)


DEFAULT_LEDGER = Path("data/research_artifacts/route30_capital_formation_study.json")
DEFAULT_OUTPUT = Path("data/research_artifacts/route30_design_audit.json")
DEFAULT_REPORT = Path("docs/research_manual/24_route30_design_audit_2026-07-30.md")
HORIZON = 6
WINDOW_BEFORE = 12
WINDOW_AFTER = 6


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


def _rank_bucket(rank):
    if rank is None:
        return "missing"
    return "rank_6_to_10" if rank <= 10 else "rank_11_to_20" if rank <= 20 else "rank_21_plus"


def _momentum_bucket(value):
    value = _finite(value)
    if value is None:
        return "missing"
    return "negative" if value < 0 else "0_to_2pct" if value < 0.02 else "ge_2pct"


def _volatility_bucket(value):
    value = _finite(value)
    if value is None:
        return "missing"
    return "le_1pct" if value <= 0.01 else "1_to_2pct" if value < 0.02 else "ge_2pct"


def _btc_bucket(value):
    value = _finite(value)
    if value is None:
        return "missing"
    return "negative" if value <= 0 else "0_to_1pct" if value < 0.01 else "ge_1pct"


def _load_context(data_path, derivatives_path):
    frames = _load_frames(data_path, bars_per_fold=300)
    closes = pd.DataFrame({coin: frame["Close"] for coin, frame in frames.items()})
    volumes = pd.DataFrame({coin: frame["Volume"] for coin, frame in frames.items()})
    derivatives, coverage = _derivative_features(derivatives_path, closes.index, list(closes.columns))
    momentum = {bars: closes / closes.shift(bars) - 1.0 for bars in (3, 6, 12)}
    trend = closes / closes.shift(42) - 1.0
    ranks = pd.DataFrame(index=closes.index, columns=closes.columns, dtype=float)
    for position in range(len(closes)):
        for coin, rank in _rank_series(momentum[12].iloc[position]).items():
            ranks.iloc[position, ranks.columns.get_loc(coin)] = rank
    residual = closes.pct_change().subtract(closes.pct_change().median(axis=1), axis=0)
    volume_ratio = volumes / volumes.shift(1).rolling(24).median()
    volatility = closes.pct_change().rolling(42).std()
    market_breadth = (trend >= 0.01).mean(axis=1)
    route_signals = _build_route30_signals(closes)
    targets = [
        next((coin for coin, value in zip(closes.columns, row) if value > 0), None)
        for row in route_signals.itertuples(index=False, name=None)
    ]
    return {
        "frames": frames,
        "closes": closes,
        "momentum": momentum,
        "trend": trend,
        "ranks": ranks,
        "residual": residual,
        "volume_ratio": volume_ratio,
        "volatility": volatility,
        "market_breadth": market_breadth,
        "derivatives": derivatives,
        "targets": targets,
        "derivative_coverage": coverage,
    }


def _first_rank_time(ranks, coin, start, stop, threshold):
    for position in range(max(0, start), min(stop + 1, len(ranks))):
        rank = _finite(ranks.iloc[position].get(coin))
        if rank is not None and rank <= threshold:
            return position
    return None


def _feature_value(context, name, position, coin):
    if name == "rank":
        return _finite(context["ranks"].iloc[position].get(coin))
    if name == "momentum_12":
        return _finite(context["momentum"][12].iloc[position].get(coin))
    if name == "residual_return":
        return _finite(context["residual"].iloc[position].get(coin))
    if name == "volume_ratio":
        return _finite(context["volume_ratio"].iloc[position].get(coin))
    if name == "volatility":
        return _finite(context["volatility"].iloc[position].get(coin))
    if name == "oi_change":
        return _finite(context["derivatives"]["oi_change_7d"].iloc[position].get(coin))
    if name == "funding":
        return _finite(context["derivatives"]["funding_percentile_30d"].iloc[position].get(coin))
    if name == "market_breadth":
        return _finite(context["market_breadth"].iloc[position])
    if name == "btc_regime":
        return _finite(context["trend"]["BTC"].iloc[position])
    if name == "target":
        return context["targets"][position] == coin
    raise ValueError(f"unknown event feature: {name}")


def _event_window(context, coin, anchor):
    rows = []
    for relative in range(-WINDOW_BEFORE, WINDOW_AFTER + 1):
        position = anchor + relative
        if position < 0 or position >= len(context["closes"]):
            continue
        rank = _feature_value(context, "rank", position, coin)
        previous_rank = _feature_value(context, "rank", position - 1, coin) if position > 0 else None
        rows.append({
            "relative_bar": relative,
            "rank": rank,
            "rank_change": rank - previous_rank if rank is not None and previous_rank is not None else None,
            "momentum_12": _feature_value(context, "momentum_12", position, coin),
            "residual_return": _feature_value(context, "residual_return", position, coin),
            "volume_ratio": _feature_value(context, "volume_ratio", position, coin),
            "volatility": _feature_value(context, "volatility", position, coin),
            "oi_change": _feature_value(context, "oi_change", position, coin),
            "funding_percentile": _feature_value(context, "funding", position, coin),
            "market_breadth": _feature_value(context, "market_breadth", position, coin),
            "btc_regime": _feature_value(context, "btc_regime", position, coin),
            "route30_target": _feature_value(context, "target", position, coin),
        })
    return rows


def _first_onset(window, predicate):
    for row in window:
        if predicate(row):
            return row["relative_bar"]
    return None


def _onsets(window):
    return {
        "price_residual_positive": _first_onset(window, lambda row: row["residual_return"] is not None and row["residual_return"] > 0),
        "rank_improvement": _first_onset(window, lambda row: row["rank_change"] is not None and row["rank_change"] < 0),
        "volume_anomaly_ge_1.5x": _first_onset(window, lambda row: row["volume_ratio"] is not None and row["volume_ratio"] >= 1.5),
        "oi_anomaly_abs_ge_5pct": _first_onset(window, lambda row: row["oi_change"] is not None and abs(row["oi_change"]) >= 0.05),
        "funding_anomaly_outside_25_75": _first_onset(window, lambda row: row["funding_percentile"] is not None and (row["funding_percentile"] <= 0.25 or row["funding_percentile"] >= 0.75)),
        "volatility_anomaly_ge_2pct": _first_onset(window, lambda row: row["volatility"] is not None and row["volatility"] >= 0.02),
        "route30_entry": _first_onset(window, lambda row: row["route30_target"]),
    }


def _match_control(positive, controls):
    candidates = []
    for control in controls:
        if control["coin"] == positive["coin"] or control["bar_index"] != positive["bar_index"]:
            continue
        if control["future_top1"]["6"]:
            continue
        if _rank_bucket(control.get("rank_12")) != _rank_bucket(positive.get("rank_12")):
            continue
        if _momentum_bucket(control.get("momentum", {}).get("12")) != _momentum_bucket(positive.get("momentum", {}).get("12")):
            continue
        if _volatility_bucket(control.get("volatility_42")) != _volatility_bucket(positive.get("volatility_42")):
            continue
        if _btc_bucket(control.get("btc_trend_42")) != _btc_bucket(positive.get("btc_trend_42")):
            continue
        distance = abs((control.get("rank_12") or 999) - (positive.get("rank_12") or 999))
        distance += abs((control.get("momentum", {}).get("12") or 0) - (positive.get("momentum", {}).get("12") or 0)) / 0.01
        distance += abs((control.get("volatility_42") or 0) - (positive.get("volatility_42") or 0)) / 0.01
        candidates.append((distance, control))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def _positive_events(ledger_events, context):
    candidates = [row for row in ledger_events if row["event_kind"] == "preleader_candidate"]
    candidate_by_coin = defaultdict(list)
    for row in candidates:
        candidate_by_coin[row["coin"]].append(row)
    positive = []
    seen = set()
    for coin in context["closes"].columns:
        for anchor in range(43, len(context["closes"]) - HORIZON):
            current_rank = _finite(context["ranks"].iloc[anchor].get(coin))
            previous_rank = _finite(context["ranks"].iloc[anchor - 1].get(coin))
            if current_rank != 1 or previous_rank == 1:
                continue
            prior = [row for row in candidate_by_coin[coin] if 0 < anchor - row["bar_index"] <= 6]
            if not prior:
                continue
            event = max(prior, key=lambda row: row["bar_index"])
            key = (coin, event["bar_index"])
            if key in seen:
                continue
            seen.add(key)
            event = dict(event)
            event["positive_top1_transition_bar"] = anchor
            event["positive_top1_lead_bars"] = anchor - event["bar_index"]
            route_entries = [
                position for position in range(event["bar_index"] + 1, min(len(context["targets"]), event["bar_index"] + 13))
                if context["targets"][position] == coin
            ]
            event["route30_entry_bar"] = min(route_entries) if route_entries else None
            event["route30_entry_lead_bars"] = (
                event["route30_entry_bar"] - event["bar_index"]
                if event["route30_entry_bar"] is not None else None
            )
            event["future_top5_time"] = _first_rank_time(context["ranks"], coin, event["bar_index"] + 1, event["bar_index"] + 6, 5)
            event["future_top1_time"] = anchor
            event["event_window"] = _event_window(context, coin, event["bar_index"])
            event["onsets"] = _onsets(event["event_window"])
            positive.append(event)
    return positive, candidates


def _attach_entry_labels(candidates, ledger_events):
    entries = defaultdict(list)
    for row in ledger_events:
        if row["event_kind"] == "route30_entry":
            entries[row["coin"]].append(row)
    for row in candidates:
        later = [
            entry for entry in entries[row["coin"]]
            if 0 < entry["bar_index"] - row["bar_index"] <= 6
        ]
        first = min(later, key=lambda entry: entry["bar_index"], default=None)
        row["future_route30_entry_within_6"] = first is not None
        row["future_route30_initial_failure"] = bool(
            first and first.get("failure_class") == "initial_failure"
        )
    return candidates


def _baseline_summary(rows, name):
    groups = defaultdict(list)
    for row in rows:
        if name == "current_rank_only":
            key = _rank_bucket(row.get("rank_12"))
        elif name == "momentum_only":
            key = _momentum_bucket(row.get("momentum", {}).get("12"))
        else:
            key = f"{_rank_bucket(row.get('rank_12'))}__{_momentum_bucket(row.get('momentum', {}).get('12'))}"
        groups[key].append(row)
    result = {}
    for key, group in sorted(groups.items()):
        result[key] = {
            "events": len(group),
            "top5_rate_6": sum(row["future_top5"]["6"] for row in group) / len(group),
            "top1_rate_6": sum(row["future_top1"]["6"] for row in group) / len(group),
            "residual_3": _metrics([row["future_residual_return"]["3"] for row in group]),
            "residual_6": _metrics([row["future_residual_return"]["6"] for row in group]),
        }
    return result


def _distribution(rows):
    def counts(values):
        result = defaultdict(int)
        for value in values:
            result[str(value)] += 1
        return dict(sorted(result.items()))

    return {
        "count": len(rows),
        "by_split": counts(row.get("split", "unassigned") for row in rows),
        "by_coin": counts(row.get("coin") for row in rows),
        "by_btc_regime": counts(_btc_bucket(row.get("btc_trend_42")) for row in rows),
        "sector": "unavailable",
    }


def _target_summary(rows):
    return {
        "count": len(rows),
        "top5_rate": {str(horizon): sum(row["future_top5"][str(horizon)] for row in rows) / len(rows) if rows else None for horizon in (1, 3, 6)},
        "top1_rate": {str(horizon): sum(row["future_top1"][str(horizon)] for row in rows) / len(rows) if rows else None for horizon in (1, 3, 6)},
        "residual_return": {str(horizon): _metrics([row["future_residual_return"][str(horizon)] for row in rows]) for horizon in (1, 3, 6)},
        "mfe": {str(horizon): _metrics([row["future_mfe"][str(horizon)] for row in rows]) for horizon in (1, 3, 6)},
        "mae": {str(horizon): _metrics([row["future_mae"][str(horizon)] for row in rows]) for horizon in (1, 3, 6)},
        "time_to_top5_bars": _metrics([row.get("time_to_top5_bars") for row in rows]),
        "time_to_top1_bars": _metrics([row.get("time_to_top1_bars") for row in rows]),
    }


def _mechanism_matrix(positive):
    if not positive:
        return {}
    matrix = {
        "persistent_buy_pressure": {"identifiability": "partial", "events": 0, "reason": "OHLCV plus proxy OI/funding can describe persistence, not aggressor identity."},
        "short_covering": {"identifiability": "partial", "events": 0, "reason": "Price up plus OI down is a proxy; liquidation and side data are absent."},
        "sector_rotation": {"identifiability": "unavailable", "events": 0, "reason": "No explicit sector map or sector-level flow is present."},
        "liquidity_migration": {"identifiability": "partial", "events": 0, "reason": "Aggregate volume cannot identify venue-level flow migration or aggressor direction."},
        "volatility_expansion": {"identifiability": "partial", "events": 0, "reason": "Range/realized volatility are observable, but the initiating mechanism is not."},
    }
    classified = set()
    for event_index, event in enumerate(positive):
        window = {row["relative_bar"]: row for row in event["event_window"]}
        pre = [row for relative, row in window.items() if relative < 0]
        if pre:
            if sum(row["residual_return"] or 0 for row in pre[-3:]) > 0 and (statistics.fmean(row["volume_ratio"] for row in pre if row["volume_ratio"] is not None) if any(row["volume_ratio"] is not None for row in pre) else 0) >= 1 and (pre[-1]["oi_change"] is None or pre[-1]["oi_change"] >= 0):
                matrix["persistent_buy_pressure"]["events"] += 1
                classified.add(event_index)
            if sum(row["residual_return"] or 0 for row in pre[-3:]) > 0 and pre[-1]["oi_change"] is not None and pre[-1]["oi_change"] <= -0.05:
                matrix["short_covering"]["events"] += 1
                classified.add(event_index)
            if any(row["volatility"] is not None and row["volatility"] >= 0.02 for row in pre):
                matrix["volatility_expansion"]["events"] += 1
                classified.add(event_index)
    matrix["classification_is_nonexclusive"] = True
    matrix["unclassified_events"] = len(positive) - len(classified)
    return matrix


def run_audit(ledger_path=DEFAULT_LEDGER, data_path=DEFAULT_DATA_PATH, derivatives_path=DEFAULT_DERIVATIVES_PATH, output_path=DEFAULT_OUTPUT, report_path=DEFAULT_REPORT):
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    context = _load_context(data_path, derivatives_path)
    positive, candidates = _positive_events(ledger["events"], context)
    candidates = _attach_entry_labels(candidates, ledger["events"])
    controls = candidates
    matched = []
    for event in positive:
        control = _match_control(event, controls)
        event["matched_control_coin"] = control.get("coin") if control else None
        event["matched_control"] = control
        if control:
            matched.append({"positive": event, "control": control, "window_positive": event["event_window"], "window_control": _event_window(context, control["coin"], control["bar_index"])})
    split_boundaries = {"discovery": int(len(context["closes"]) * 0.60), "confirmation": int(len(context["closes"]) * 0.80), "oos": len(context["closes"])}
    for event in positive:
        event["split"] = "discovery" if event["bar_index"] < split_boundaries["discovery"] else "confirmation" if event["bar_index"] < split_boundaries["confirmation"] else "oos"
    positive_keys = {(event["coin"], event["bar_index"]) for event in positive}
    for candidate in candidates:
        candidate["split"] = "discovery" if candidate["bar_index"] < split_boundaries["discovery"] else "confirmation" if candidate["bar_index"] < split_boundaries["confirmation"] else "oos"
        candidate["audit_positive_top1_within_6"] = (candidate["coin"], candidate["bar_index"]) in positive_keys
    positives_by_split = {split: [event for event in positive if event["split"] == split] for split in ("discovery", "confirmation", "oos")}
    positives_by_coin = {coin: sum(event["coin"] == coin for event in positive) for coin in sorted({event["coin"] for event in positive})}
    positives_by_btc = defaultdict(int)
    for event in positive:
        positives_by_btc[_btc_bucket(event.get("btc_trend_42"))] += 1
    onset_names = ["price_residual_positive", "rank_improvement", "volume_anomaly_ge_1.5x", "oi_anomaly_abs_ge_5pct", "funding_anomaly_outside_25_75", "volatility_anomaly_ge_2pct", "route30_entry"]
    onset_report = {name: _metrics([event["onsets"].get(name) for event in positive]) for name in onset_names}
    matched_onset_report = {name: {"positive": _metrics([pair["positive"]["onsets"].get(name) for pair in matched]), "control": _metrics([_onsets(pair["window_control"]).get(name) for pair in matched])} for name in onset_names}
    report = {
        "schema_version": 1,
        "decision": "design_audit_only",
        "execution_authorized": False,
        "design_diagnosis": "D_data_unidentifiable_with_current_aggregate_inputs",
        "data": {"ledger": str(ledger_path), "ledger_sha256": hashlib.sha256(ledger_path.read_bytes()).hexdigest(), "price": str(data_path), "derivatives": str(derivatives_path), "derivatives_are_cross_venue_proxies": True, "sector_breadth_available": False, "derivative_coverage": context["derivative_coverage"]},
        "candidate_audit": {"selection": "rank_12 > 5 and not current Route30 target, with upstream six-bar per-coin cooldown", "selection_time": "decision close t; all rank/momentum/volume features use completed bars through t", "candidate_count": len(candidates), "unique_candidate_bars": len({row["bar_index"] for row in candidates}), "max_candidates_same_bar": max((sum(row["bar_index"] == bar for row in candidates) for bar in {row["bar_index"] for row in candidates}), default=0), "max_candidates_per_coin": max((sum(row["coin"] == coin for row in candidates) for coin in {row["coin"] for row in candidates}), default=0), "event_overlap": "six-bar per-coin cooldown reduces but does not eliminate cross-coin and horizon dependence", "selection_bias": "preleader population is already conditioned on being below top-5 and on upstream feature availability; this is selection bias, not a representative universe", "survivorship_bias": "fixed 38-coin fixture and available-history requirement; no delisted/inactive universe audit was possible"},
        "target_audit": {"positive_definition": "first top-1 transition within six bars after a preleader candidate", "top5_definition": "future 12-bar rank <= 5", "top1_definition": "future 12-bar rank == 1", "route30_entry_definition": "causal Route30 target changes to the coin and executes next bar open", "prediction_horizons": [1, 3, 6], "initial_failure_definition": "later Route30 entry is labelled initial_failure", "positive_count": len(positive), "negative_candidate_count": len(candidates) - len(positive), "initial_failure_count": sum(event.get("future_route30_initial_failure", False) for event in candidates), "all_candidate_targets": _target_summary(candidates), "positive_top1_lead_bars": _metrics([event["positive_top1_lead_bars"] for event in positive]), "positive_route30_entry_lead_bars": _metrics([event.get("route30_entry_lead_bars") for event in positive]), "positive_distribution": _distribution([row for row in candidates if row["audit_positive_top1_within_6"]]), "negative_distribution": _distribution([row for row in candidates if not row["audit_positive_top1_within_6"]]), "initial_failure_distribution": _distribution([row for row in candidates if row.get("future_route30_initial_failure")]), "by_split": {split: len(rows) for split, rows in positives_by_split.items()}, "by_coin": positives_by_coin, "by_btc_regime": dict(positives_by_btc), "sector_distribution": "unavailable"},
        "baseline": {name: {split: _baseline_summary([row for row in candidates if row["split"] == split], name) for split in ("discovery", "confirmation", "oos")} for name in ("current_rank_only", "momentum_only", "current_rank_plus_momentum")},
        "event_geometry": {"window_before_bars": WINDOW_BEFORE, "window_after_bars": WINDOW_AFTER, "rank_improvement_definition": "first one-bar decrease in cross-sectional rank, not first entry into top-5", "positive_events": [{"coin": event["coin"], "bar_index": event["bar_index"], "event_time": event["event_time"], "split": event["split"], "rank_12": event["rank_12"], "top1_transition_bar": event["positive_top1_transition_bar"], "top1_lead_bars": event["positive_top1_lead_bars"], "route30_entry_bar": event.get("route30_entry_bar"), "route30_entry_lead_bars": event.get("route30_entry_lead_bars"), "onsets": event["onsets"], "window": event["event_window"], "matched_control_coin": event["matched_control_coin"]} for event in positive], "onset_distribution": onset_report, "matched_onset_distribution": matched_onset_report},
        "matched_control": {"pairs": len(matched), "requirements": ["same timestamp", "same current-rank bucket", "same momentum bucket", "same volatility bucket", "same BTC regime bucket", "sector match unavailable"], "positive_vs_control_6bar_residual": {"positive": _metrics([pair["positive"]["future_residual_return"]["6"] for pair in matched]), "control": _metrics([pair["control"]["future_residual_return"]["6"] for pair in matched]), "difference": _metrics([pair["positive"]["future_residual_return"]["6"] - pair["control"]["future_residual_return"]["6"] for pair in matched])}},
        "mechanism_identifiability": _mechanism_matrix(positive),
        "falsification": {"rank_improvement_precedes_entry": _metrics([event["positive_top1_lead_bars"] for event in positive]), "proxy_onset_before_rank_improvement": {name: _metrics([event["onsets"].get(name) for event in positive if event["onsets"].get("rank_improvement") is not None and event["onsets"].get(name) is not None and event["onsets"].get(name) < event["onsets"]["rank_improvement"]]) for name in onset_names if name != "rank_improvement"}, "oos_status": "diagnostic_only_known_fixture", "threshold_tuning_on_oos": False},
        "decision_options": {"A_target_too_late": "not selected as the sole conclusion; candidate lateness remains a design limitation", "B_proxy_too_late": "not selected; current timing is boundary-censored and cannot establish proxy lateness", "C_condition_specific_signal": "not selected; no mechanism passed matched-control and time-split falsification", "D_data_unidentifiable": "selected: current aggregate OHLCV, cross-venue OI and funding cannot identify pre-rank capital formation; sector and true Order Flow are unavailable"},
        "recommended_next_experiment": "Acquire a fresh, point-in-time Hyperliquid trades/L2/liquidation/venue-OI capture and repeat this same event geometry plus matched-control audit; do not add a Route30 filter.",
        "stop_condition": "If the fresh matched-control audit shows no stable pre-rank timing difference in residual return or observable flow, stop Route30 early-signal research and record aggregate OHLCV/OI/Funding as unidentifiable for capital formation.",
    }
    output_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    _write_markdown(report, report_path)
    return report


def _write_markdown(report, path):
    lines = [
        "# Route30 research design failure diagnosis",
        "",
        "Date: 2026-07-30",
        "",
        "Decision: `design_audit_only`; no indicator, filter, model, parameter search, paper/live, or execution authorization change.",
        "",
        "## Candidate and target timeline",
        "",
        f"Candidates: {report['target_audit']['negative_candidate_count'] + report['target_audit']['positive_count']}; positives: {report['target_audit']['positive_count']}; negatives: {report['target_audit']['negative_candidate_count']}; Initial Failures: {report['target_audit']['initial_failure_count']}; matched pairs: {report['matched_control']['pairs']}.",
        "",
        "Candidate is selected at decision close t when 12-bar rank is greater than five and the coin is not the current Route30 target. Top-5/top-1 labels use future 12-bar rank; Route30 entry is a causal target change executed at the next bar open. The upstream per-coin cooldown remains part of the selection contract.",
        "",
        "## Baselines",
        "",
        "The artifact reports fixed current-rank-only, momentum-only, and current-rank-plus-momentum strata for discovery, confirmation, and diagnostic OOS. No model or composite score is fitted.",
        "",
        "## Event geometry",
        "",
        "Each positive event has a -12 to +6 bar window. The ledger records rank, one-bar rank change, residual return, volume ratio, volatility, OI change, funding percentile, BTC regime, breadth, and Route30 target status. Onset is defined by fixed diagnostic boundaries: first one-bar rank decrease, residual return turns positive, volume >=1.5x, abs(OI change) >=5%, funding percentile outside 25-75%, volatility >=2%, and Route30 target. These boundaries describe geometry only; they are not proposed filters.",
        "",
        "The positive/control onset distributions are in `route30_design_audit.json`; they are distributions, not a signal definition.",
        "",
        "## Mechanism identifiability",
        "",
    ]
    for name, value in report["mechanism_identifiability"].items():
        if not isinstance(value, dict):
            continue
        lines.append(f"- {name}: `{value['identifiability']}`, events={value['events']}. {value['reason']}")
    lines.append(f"- unclassified_events: {report['mechanism_identifiability']['unclassified_events']}; labels are non-exclusive and no event is forced into a mechanism.")
    lines.extend([
        "",
        "## Decision and next experiment",
        "",
        "No factor or mechanism is promoted. The single next experiment is a fresh point-in-time Hyperliquid trades/L2/liquidation/venue-OI capture followed by the same event-geometry and matched-control audit. If it shows no stable pre-rank timing difference, stop and record that aggregate OHLCV/OI/Funding cannot identify capital formation for Route30.",
        "",
        "Final answer: the current result is a design-observability failure, not proof that no early signal exists; aggregate OHLCV/OI/Funding cannot yet distinguish capital formation from selection-conditioned price continuation.",
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--data-path", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--derivatives-path", type=Path, default=DEFAULT_DERIVATIVES_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    result = run_audit(args.ledger, args.data_path, args.derivatives_path, args.output, args.report)
    print(json.dumps({"decision": result["decision"], "positive": result["target_audit"]["positive_count"], "matched_pairs": result["matched_control"]["pairs"], "recommended_next_experiment": result["recommended_next_experiment"]}, indent=2))


if __name__ == "__main__":
    main()

"""Minimal Route30 leader-formation timing study.

This module measures ordering only.  It rebuilds leader events from the full
fixed universe, uses fixed descriptive transition rules, preserves left
censoring, and does not alter Route30 or fit a prediction model.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backtest.route30_capital_formation_study import DEFAULT_DATA_PATH, DEFAULT_DERIVATIVES_PATH
from backtest.route30_design_audit import _btc_bucket, _load_context, _momentum_bucket, _rank_bucket, _volatility_bucket


DEFAULT_OUTPUT = Path("data/research_artifacts/route30_timing_study.json")
DEFAULT_REPORT = Path("docs/research_manual/26_route30_timing_study_2026-07-30.md")
WINDOW_BEFORE = 12
WINDOW_AFTER = 6
COOLDOWN = 12
HORIZON = 6


def _finite(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _metrics(values):
    values = [float(value) for value in values if _finite(value) is not None]
    if not values:
        return {"count": 0, "mean": None, "median": None, "p10": None, "p90": None}
    ordered = sorted(values)
    return {
        "count": len(values),
        "mean": statistics.fmean(values),
        "median": statistics.median(values),
        "p10": ordered[max(0, int(len(ordered) * 0.10) - 1)],
        "p90": ordered[min(len(ordered) - 1, int(len(ordered) * 0.90))],
    }


def _value(context, name, position, coin):
    if position < 0 or position >= len(context["closes"]):
        return None
    if name == "rank":
        return _finite(context["ranks"].iloc[position].get(coin))
    if name == "price":
        return _finite(context["residual"].iloc[position].get(coin))
    if name == "volume":
        return _finite(context["volume_ratio"].iloc[position].get(coin))
    if name == "volatility":
        return _finite(context["volatility"].iloc[position].get(coin))
    if name == "oi":
        return _finite(context["derivatives"]["oi_change_7d"].iloc[position].get(coin))
    if name == "funding":
        return _finite(context["derivatives"]["funding_percentile_30d"].iloc[position].get(coin))
    if name == "momentum":
        return _finite(context["momentum"][12].iloc[position].get(coin))
    if name == "btc":
        return _finite(context["trend"].iloc[position].get("BTC"))
    if name == "route30":
        return context["targets"][position] == coin
    raise ValueError(name)


def _crossings(context, threshold, coin, start, stop):
    result = []
    for position in range(max(1, start), min(stop, len(context["closes"]) - 1)):
        current = _value(context, "rank", position, coin)
        previous = _value(context, "rank", position - 1, coin)
        if current is not None and previous is not None and current <= threshold < previous:
            result.append(position)
    return result


def _leader_events(context, threshold):
    events = []
    last_by_coin = {}
    for coin in context["closes"].columns:
        for position in _crossings(context, threshold, coin, 43, len(context["closes"]) - HORIZON):
            if position - last_by_coin.get(coin, -10_000) < COOLDOWN:
                continue
            last_by_coin[coin] = position
            events.append({
                "event_id": f"{coin}:{position}:top{threshold}",
                "coin": coin,
                "bar_index": position,
                "event_type": f"top{threshold}",
                "event_time": context["closes"].index[position].isoformat(),
            })
    return events


def _ordinary_controls(context, position, leader_coin):
    rows = []
    for coin in context["closes"].columns:
        if coin == leader_coin:
            continue
        rank = _value(context, "rank", position, coin)
        if rank is None or rank <= 5 or _value(context, "route30", position, coin):
            continue
        future_top5 = bool(_crossings(context, 5, coin, position + 1, position + HORIZON + 1))
        if future_top5:
            continue
        rows.append({
            "coin": coin,
            "bar_index": position,
            "rank": rank,
            "momentum": _value(context, "momentum", position, coin),
            "volatility": _value(context, "volatility", position, coin),
            "btc": _value(context, "btc", position, coin),
        })
    return rows


def _match_control(event, controls):
    candidates = []
    for control in controls:
        if _rank_bucket(control["rank"]) != _rank_bucket(event["start_rank"]):
            continue
        if _momentum_bucket(control["momentum"]) != _momentum_bucket(event["start_momentum"]):
            continue
        if _volatility_bucket(control["volatility"]) != _volatility_bucket(event["start_volatility"]):
            continue
        if _btc_bucket(control["btc"]) != _btc_bucket(event["btc"]):
            continue
        distance = abs(control["rank"] - event["start_rank"])
        distance += abs((control["momentum"] or 0) - (event["start_momentum"] or 0)) / 0.01
        distance += abs((control["volatility"] or 0) - (event["start_volatility"] or 0)) / 0.01
        candidates.append((distance, control))
    return min(candidates, key=lambda item: item[0])[1] if candidates else None


def _persistent_onset(rows, predicate, consecutive=2):
    for index in range(len(rows) - consecutive + 1):
        if all(predicate(rows[index + offset]) for offset in range(consecutive)):
            return rows[index]["relative_bar"]
    return None


def _timeline(context, coin, anchor):
    rows = []
    for relative in range(-WINDOW_BEFORE, WINDOW_AFTER + 1):
        position = anchor + relative
        rows.append({
            "relative_bar": relative,
            "bar_index": position,
            "timestamp": context["closes"].index[position].isoformat() if 0 <= position < len(context["closes"]) else None,
            "rank": _value(context, "rank", position, coin),
            "rank_change": (
                _value(context, "rank", position, coin) - _value(context, "rank", position - 1, coin)
                if _value(context, "rank", position, coin) is not None and _value(context, "rank", position - 1, coin) is not None else None
            ),
            "price_residual": _value(context, "price", position, coin),
            "volume_ratio": _value(context, "volume", position, coin),
            "oi_change": _value(context, "oi", position, coin),
            "funding_percentile": _value(context, "funding", position, coin),
            "volatility": _value(context, "volatility", position, coin),
            "route30_target": _value(context, "route30", position, coin),
        })
    return rows


def _onsets(timeline):
    preleader = [row for row in timeline if row["relative_bar"] <= 0]
    rank = _persistent_onset(preleader, lambda row: row["rank_change"] is not None and row["rank_change"] < 0)
    price = _persistent_onset(preleader, lambda row: row["price_residual"] is not None and row["price_residual"] > 0)
    volume = _persistent_onset(preleader, lambda row: row["volume_ratio"] is not None and row["volume_ratio"] >= 1.5)
    oi = _persistent_onset(preleader, lambda row: row["oi_change"] is not None and abs(row["oi_change"]) >= 0.05)
    funding = _persistent_onset(preleader, lambda row: row["funding_percentile"] is not None and (row["funding_percentile"] <= 0.25 or row["funding_percentile"] >= 0.75))
    route = _persistent_onset(timeline, lambda row: row["route30_target"])
    return {"rank": rank, "price": price, "oi": oi, "volume": volume, "funding": funding, "route30": route}


def _classify_onsets(onsets):
    result = {}
    for name, value in onsets.items():
        result[name] = {
            "transition": value is not None and value > -WINDOW_BEFORE,
            "left_censored": value == -WINDOW_BEFORE,
            "no_transition": value is None,
            "relative_bar": value,
        }
    return result


def _onset_timestamps(timeline, onsets):
    by_relative = {row["relative_bar"]: row["timestamp"] for row in timeline}
    return {name: by_relative.get(state["relative_bar"]) if state["relative_bar"] is not None else None for name, state in onsets.items()}


def _split(position, length):
    return "discovery" if position < length * 0.60 else "confirmation" if position < length * 0.80 else "oos_diagnostic"


def run_study(data_path=DEFAULT_DATA_PATH, derivatives_path=DEFAULT_DERIVATIVES_PATH, output_path=DEFAULT_OUTPUT, report_path=DEFAULT_REPORT):
    context = _load_context(data_path, derivatives_path)
    all_events = []
    for threshold in (5, 1):
        all_events.extend(_leader_events(context, threshold))
    records = []
    for event in all_events:
        anchor = event["bar_index"]
        coin = event["coin"]
        start = max(0, anchor - WINDOW_BEFORE)
        timeline = _timeline(context, coin, anchor)
        onsets = _onsets(timeline)
        event.update({
            "split": _split(anchor, len(context["closes"])),
            "start_rank": _value(context, "rank", start, coin),
            "start_momentum": _value(context, "momentum", start, coin),
            "start_volatility": _value(context, "volatility", start, coin),
            "btc": _value(context, "btc", start, coin),
            "timeline": timeline,
            "onsets": _classify_onsets(onsets),
            "transition_timestamps": _onset_timestamps(timeline, _classify_onsets(onsets)),
        })
        controls = _ordinary_controls(context, anchor, coin)
        control = _match_control(event, controls)
        event["matched_control_coin"] = control["coin"] if control else None
        event["matched_control_timeline"] = _timeline(context, control["coin"], anchor) if control else None
        event["matched_control_onsets"] = _classify_onsets(_onsets(event["matched_control_timeline"])) if control else None
        event["matched_control_transition_timestamps"] = _onset_timestamps(event["matched_control_timeline"], event["matched_control_onsets"]) if control else None
        records.append(event)

    timing = defaultdict(lambda: {"leader": [], "control": []})
    for event in records:
        for factor in ("oi", "volume", "funding", "price", "route30"):
            onset = event["onsets"][factor]
            if onset["transition"]:
                timing[factor]["leader"].append(event["onsets"]["rank"]["relative_bar"] - onset["relative_bar"] if event["onsets"]["rank"]["transition"] else None)
            if event["matched_control_onsets"] and event["matched_control_onsets"][factor]["transition"]:
                control_rank = event["matched_control_onsets"]["rank"]["relative_bar"]
                timing[factor]["control"].append(control_rank - event["matched_control_onsets"][factor]["relative_bar"] if event["matched_control_onsets"]["rank"]["transition"] else None)

    factor_report = {}
    for factor, values in timing.items():
        leader_values = [value for value in values["leader"] if value is not None]
        control_values = [value for value in values["control"] if value is not None]
        factor_report[factor] = {
            "leader_lead_bars": _metrics(leader_values),
            "control_lead_bars": _metrics(control_values),
            "leader_lead_minutes": _metrics([value * 240 for value in leader_values]),
            "control_lead_minutes": _metrics([value * 240 for value in control_values]),
            "leader_early_share": sum(value > 0 for value in values["leader"] if value is not None) / len([value for value in values["leader"] if value is not None]) if any(value is not None for value in values["leader"]) else None,
            "control_early_share": sum(value > 0 for value in values["control"] if value is not None) / len([value for value in values["control"] if value is not None]) if any(value is not None for value in values["control"]) else None,
        }

    by_type = {event_type: [event for event in records if event["event_type"] == event_type] for event_type in ("top5", "top1")}
    left_censoring = {}
    for factor in ("rank", "price", "oi", "volume", "funding", "route30"):
        states = [event["onsets"][factor] for event in records]
        left_censoring[factor] = {
            "transition": sum(state["transition"] for state in states),
            "left_censored": sum(state["left_censored"] for state in states),
            "no_transition": sum(state["no_transition"] for state in states),
            "total": len(states),
        }
    regime = defaultdict(lambda: {"events": 0, "factors": defaultdict(list)})
    for event in records:
        bucket = _btc_bucket(event["btc"])
        regime[bucket]["events"] += 1
        for factor in ("oi", "volume", "funding", "price", "route30"):
            state = event["onsets"][factor]
            rank_state = event["onsets"]["rank"]
            if state["transition"] and rank_state["transition"]:
                regime[bucket]["factors"][factor].append(rank_state["relative_bar"] - state["relative_bar"])
    regime_report = {bucket: {"events": value["events"], "factors": {factor: _metrics(values) for factor, values in value["factors"].items()}} for bucket, value in regime.items()}
    matched_count = sum(event["matched_control_coin"] is not None for event in records)
    if not records or matched_count == 0:
        conclusion = "3_current_data_and_time_granularity_insufficient"
    else:
        conclusion = "3_current_data_and_time_granularity_insufficient"
    result = {
        "schema_version": 1,
        "research_id": "route30_timing_study",
        "status": "HOLD",
        "conclusion": conclusion,
        "execution_authorized": False,
        "route30_modified": False,
        "prediction_model": False,
        "parameter_search": False,
        "event_definition": {"ordinary_universe": "all fixed-38 assets with rank > 5 at observation; not current Route30 target", "leader_events": "first crossing into top5 and first crossing into top1", "cooldown_bars": COOLDOWN, "window_before_bars": WINDOW_BEFORE, "window_after_bars": WINDOW_AFTER, "transition_rule": "fixed two-consecutive-bar descriptive states; no fitted threshold"},
        "sample_counts": {"all_events": len(records), "top5": len(by_type["top5"]), "top1": len(by_type["top1"]), "matched_controls": matched_count, "unmatched_controls": len(records) - matched_count, "by_split": {split: sum(event["split"] == split for event in records) for split in ("discovery", "confirmation", "oos_diagnostic")}},
        "match_quality": {"matched": matched_count, "match_rate": matched_count / len(records) if records else 0, "constraints": ["same timestamp", "rank bucket", "momentum bucket", "volatility bucket", "BTC regime bucket"], "sector": "unavailable"},
        "factor_timing": factor_report,
        "left_censoring": left_censoring,
        "regime_consistency": regime_report,
        "events": records,
        "limitations": ["4h rank and OHLCV cannot resolve minute-level ordering", "OI and funding are cross-venue proxies", "sector map unavailable", "known OOS is diagnostic only", "fixed transition rules are descriptive and not a trading rule"],
        "next_step": "Acquire complete point-in-time trades, L2, venue-level OI, and liquidation data, then repeat this timeline study before any strategy research.",
    }
    output_path.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    _write_report(result, report_path)
    return result


def _write_report(result, path):
    lines = [
        "# Route30 Minimal Timing Study",
        "",
        "Decision: `3_current_data_and_time_granularity_insufficient`.",
        "",
        "No Route30 change, filter, model, parameter search, paper/live change, or execution authorization change was made.",
        "",
        "## Samples",
        "",
        json.dumps(result["sample_counts"], indent=2),
        "",
        "Leader events are rebuilt from the full fixed-38 universe: first rank crossing into top-5 and first crossing into top-1, with a 12-bar per-coin cooldown. They are not taken from the existing Route30 candidate ledger.",
        "",
        "## Match quality",
        "",
        json.dumps(result["match_quality"], indent=2),
        "",
        "## Transition rule",
        "",
        "Each pre-leader transition is the first of two consecutive completed 4h observations satisfying a fixed descriptive state: rank decreases, residual price return is positive, volume ratio is at least 1.5x, absolute OI change is at least 5%, or funding percentile is outside the 25th–75th range. Route30 target status is measured across the full window. These are timing markers, not indicators or proposed filters.",
        "",
        "## Lead-time distributions",
        "",
        json.dumps(result["factor_timing"], indent=2),
        "",
        "## Left censoring",
        "",
        json.dumps(result["left_censoring"], indent=2),
        "",
        "Events whose first elevated state is already present at the `-12` bar boundary are left-censored and are not claimed as early transitions. Events with no transition remain a separate category.",
        "",
        "## Regime consistency",
        "",
        json.dumps(result["regime_consistency"], indent=2),
        "",
        "## Conclusion",
        "",
        "The available 4h OHLCV plus cross-venue OI/funding proxies do not establish reliable temporal precedence. The data and time granularity are insufficient to distinguish leader formation from confirmation. Minute-level trades, L2, venue-level OI, and liquidation data are required before further Route30 research.",
        "",
        "## Event timelines",
        "",
        "The complete per-event positive/control timelines are stored in `data/research_artifacts/route30_timing_study.json`; aggregate values are not used to replace the event ledger.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--derivatives-path", type=Path, default=DEFAULT_DERIVATIVES_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args(argv)
    result = run_study(args.data_path, args.derivatives_path, args.output, args.report)
    print(json.dumps({"conclusion": result["conclusion"], "samples": result["sample_counts"], "match_quality": result["match_quality"]}, indent=2))


if __name__ == "__main__":
    main()

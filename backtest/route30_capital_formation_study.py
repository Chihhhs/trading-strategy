"""Research Route30's pre-leader capital-formation evidence.

This module is an event study, not a strategy implementation.  It measures
whether volume, BTC/market breadth, and derivative proxies appear before a
coin becomes a Route30 leader.  The derivative file is deliberately labelled
as a cross-venue proxy (Bybit OI/Binance funding) and is aligned to the last
completed UTC day to avoid using a same-day aggregate prematurely.

No paper/live state, selector parameters, or execution authorization are
changed by this module.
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

from apps.live_config import LIVE_UNIVERSE


DEFAULT_DATA_PATH = Path("data/research_artifacts/hyperliquid_live38_1h.json")
DEFAULT_DERIVATIVES_PATH = Path(
    "data/derivatives/bybit_oi_binance_funding_basis_240d_live_38coins.json"
)
DEFAULT_OUTPUT_PATH = Path(
    "data/research_artifacts/route30_capital_formation_study.json"
)
HORIZONS = (1, 3, 6)
MOMENTUM_WINDOWS = (3, 6, 12, 24)
TREND_BARS = 42
ROUTE30_WARMUP = 42
EVENT_COOLDOWN_BARS = 6
MIN_TREND = 0.01
VOLUME_RATIO_THRESHOLD = 1.5
OI_CHANGE_THRESHOLD = 0.05
FUNDING_Z_THRESHOLD = 2.0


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


def _sha256(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_sector_map(path: Path | None):
    if path is None:
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("sector map must be a JSON object of coin to sector")
    return {str(coin).upper(): str(sector) for coin, sector in payload.items()}


def _frame(bars):
    frame = pd.DataFrame(bars)
    frame["Date"] = pd.to_datetime(frame["time"], unit="ms", utc=True)
    frame = frame.set_index("Date")[["open", "high", "low", "close", "volume"]]
    frame.columns = ["Open", "High", "Low", "Close", "Volume"]
    return frame.astype(float)


def _load_frames(path: Path, *, bars_per_fold=300):
    """Load the fixed 38-coin fixture without importing backtesting.py."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "coins" in payload and isinstance(payload["coins"], dict):
        payload = payload["coins"]
    missing = sorted(set(LIVE_UNIVERSE) - set(payload))
    if missing:
        raise ValueError(f"fixture is missing live-universe coins: {', '.join(missing)}")
    hourly = {coin: _frame(payload[coin]) for coin in LIVE_UNIVERSE}
    four_hour = {
        coin: frame.resample("4h", label="right", closed="right")
        .agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
        .dropna()
        for coin, frame in hourly.items()
    }
    common_index = sorted(set.intersection(*(set(frame.index) for frame in four_hour.values())))
    required = bars_per_fold * 4
    if len(common_index) < required:
        raise ValueError(f"4h fixture has only {len(common_index)} common bars; need {required}")
    return {coin: frame.loc[common_index].copy() for coin, frame in four_hour.items()}


def _build_route30_signals(closes):
    """Causal reproduction of the frozen Route30 selector contract."""
    momentum = closes / closes.shift(12) - 1.0
    trend = closes / closes.shift(42) - 1.0
    signals = pd.DataFrame(0.0, index=closes.index, columns=closes.columns)
    incumbent = None
    for position in range(42, len(closes)):
        scores = momentum.iloc[position]
        trends = trend.iloc[position]
        eligible = scores.notna() & trends.notna() & (trends >= 0.01) & (scores >= 0.0)
        ranked = scores[eligible].sort_values(ascending=False)
        best = str(ranked.index[0]) if len(ranked) else None
        if incumbent is None:
            incumbent = best
        elif not bool(eligible.get(incumbent, False)):
            incumbent = best
        elif best is not None and best != incumbent:
            if float(scores[best]) - float(scores[incumbent]) >= 0.01:
                incumbent = best
        if incumbent is not None:
            signals.iloc[position, signals.columns.get_loc(incumbent)] = 1.0
    return signals


def _derivative_features(path: Path, index, coins):
    """Return conservative prior-day OI/funding features on the 4h index."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    features = {
        name: pd.DataFrame(index=index, columns=coins, dtype=float)
        for name in (
            "oi_change_7d",
            "oi_z_30d",
            "funding_rate",
            "funding_z_30d",
            "funding_percentile_30d",
            "basis_pct",
        )
    }
    coverage = {}
    for coin in coins:
        rows = payload.get(coin) or []
        frame = pd.DataFrame(rows)
        if frame.empty or "time" not in frame:
            coverage[coin] = {"rows": 0, "aligned": 0}
            continue
        frame["time"] = pd.to_datetime(frame["time"], unit="ms", utc=True)
        frame = frame.drop_duplicates("time").set_index("time").sort_index()
        for column in ("open_interest", "funding_rate", "basis_pct"):
            if column not in frame:
                frame[column] = np.nan
            frame[column] = pd.to_numeric(frame[column], errors="coerce")
        # Daily vendor rows are not treated as known until the next UTC day.
        available = index.floor("D") - pd.Timedelta(days=1)
        aligned = frame.reindex(available, method="ffill").copy()
        # Each 4h bar can point to the same prior-day row; restore the unique
        # 4h index before rolling or assigning into the feature matrices.
        aligned.index = index
        oi = aligned["open_interest"]
        features["oi_change_7d"].loc[:, coin] = oi / oi.shift(42) - 1.0
        oi_mean = oi.shift(1).rolling(180, min_periods=60).mean()
        oi_std = oi.shift(1).rolling(180, min_periods=60).std()
        features["oi_z_30d"].loc[:, coin] = (oi - oi_mean) / oi_std.replace(0, np.nan)
        funding = aligned["funding_rate"]
        features["funding_rate"].loc[:, coin] = funding
        mean = funding.shift(1).rolling(30, min_periods=10).mean()
        std = funding.shift(1).rolling(30, min_periods=10).std()
        features["funding_z_30d"].loc[:, coin] = (funding - mean) / std.replace(0, np.nan)
        features["funding_percentile_30d"].loc[:, coin] = (
            funding.rolling(181, min_periods=61).apply(
                lambda values: float(np.mean(values <= values[-1])) if len(values) else np.nan,
                raw=True,
            )
        )
        features["basis_pct"].loc[:, coin] = aligned["basis_pct"]
        coverage[coin] = {
            "rows": int(len(frame)),
            "aligned": int(aligned["open_interest"].notna().sum()),
        }
    return features, coverage


def _rank_series(values):
    valid = values.dropna().sort_values(ascending=False)
    return {coin: rank for rank, coin in enumerate(valid.index, start=1)}


def _load_route30_trade_labels(path: Path, bars_per_fold: int):
    """Map existing diagnostic trades to global 4h indexes for attribution."""
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    offsets = {
        "development_1": 0,
        "development_2": bars_per_fold,
        "development_3": bars_per_fold * 2,
        "known_oos_benchmark": bars_per_fold * 3,
    }
    labels = {}
    for fold, body in (payload.get("folds") or {}).items():
        offset = offsets.get(fold)
        if offset is None:
            continue
        for trade in body.get("trades") or []:
            # The replay executes the signal from entry_bar - 1 at the next
            # bar open; the event ledger is indexed by the decision close.
            key = (offset + int(trade["entry_bar"]) - 1, str(trade["coin"]))
            labels[key] = {
                "failure_class": trade.get("failure_class"),
                "exit_reason": trade.get("exit_reason"),
                "net_pnl_usd": trade.get("net_pnl_usd"),
            }
    return labels


def _sector_breadth(closes, sector_map, index, *, bars=12):
    if not sector_map:
        return None
    result = {}
    for sector in sorted(set(sector_map.values())):
        members = [coin for coin in closes.columns if sector_map.get(coin) == sector]
        if not members:
            continue
        returns = closes[members] / closes[members].shift(bars) - 1.0
        result[sector] = (returns > 0).mean(axis=1)
    if not result:
        return None
    return pd.DataFrame(result, index=index).mean(axis=1)


def build_event_ledger(
    frames,
    derivatives,
    *,
    sector_map=None,
    route_labels=None,
):
    closes = pd.DataFrame({coin: frame["Close"] for coin, frame in frames.items()})
    volumes = pd.DataFrame({coin: frame["Volume"] for coin, frame in frames.items()})
    index = closes.index
    momentum = {bars: closes / closes.shift(bars) - 1.0 for bars in MOMENTUM_WINDOWS}
    trend = closes / closes.shift(TREND_BARS) - 1.0
    volatility = closes.pct_change().rolling(42).std()
    volume_baseline = volumes.shift(1).rolling(24).median()
    volume_ratio = volumes / volume_baseline
    btc_trend = trend["BTC"]
    market_breadth = (trend >= MIN_TREND).mean(axis=1)
    sector_breadth = _sector_breadth(closes, sector_map, index)
    score = momentum[12]
    route_signals = _build_route30_signals(closes)
    targets = []
    for row in route_signals.itertuples(index=False, name=None):
        targets.append(next((coin for coin, value in zip(closes.columns, row) if value > 0), None))

    events = []
    last_event = defaultdict(lambda: -10_000)
    for position in range(ROUTE30_WARMUP, len(index) - max(HORIZONS)):
        ranks = _rank_series(score.iloc[position])
        target = targets[position]
        previous = targets[position - 1] if position else None
        if target and target != previous:
            coin = target
            events.append(
                _event_row(
                    "route30_entry",
                    position,
                    coin,
                    closes,
                    momentum,
                    trend,
                    volatility,
                    volume_ratio,
                    btc_trend,
                    market_breadth,
                    sector_breadth,
                    ranks,
                    derivatives,
                    target,
                    route_labels,
                    frames,
                )
            )
        # Candidate events are deliberately pre-leader: rank > 5 and not the
        # current Route30 target.  Proxy labels are observations, not filters.
        for coin in closes.columns:
            if coin == target or ranks.get(coin, 999) <= 5:
                continue
            if position - last_event[coin] < EVENT_COOLDOWN_BARS:
                continue
            row = _event_row(
                "preleader_candidate",
                position,
                coin,
                closes,
                momentum,
                trend,
                volatility,
                volume_ratio,
                btc_trend,
                market_breadth,
                sector_breadth,
                ranks,
                derivatives,
                target,
                route_labels,
                frames,
            )
            if row["valid_features"]:
                events.append(row)
                last_event[coin] = position
    return events


def _event_row(
    kind,
    position,
    coin,
    closes,
    momentum,
    trend,
    volatility,
    volume_ratio,
    btc_trend,
    market_breadth,
    sector_breadth,
    ranks,
    derivatives,
    target,
    route_labels,
    frames,
):
    timestamp = closes.index[position]
    oi_change = derivatives["oi_change_7d"].iloc[position].get(coin)
    funding = derivatives["funding_rate"].iloc[position].get(coin)
    funding_z = derivatives["funding_z_30d"].iloc[position].get(coin)
    funding_percentile = derivatives["funding_percentile_30d"].iloc[position].get(coin)
    oi_z = derivatives["oi_z_30d"].iloc[position].get(coin)
    vol_ratio = _finite(volume_ratio.iloc[position].get(coin))
    oi_change = _finite(oi_change)
    funding = _finite(funding)
    funding_z = _finite(funding_z)
    funding_percentile = _finite(funding_percentile)
    oi_z = _finite(oi_z)
    price_change = _finite(momentum[3].iloc[position].get(coin))
    valid_features = any(value is not None for value in (vol_ratio, oi_change, funding_z))
    future = {}
    future_residual = {}
    future_rank = {}
    future_rank_improvement = {}
    matched_control_residual = {}
    future_mfe = {}
    future_mae = {}
    future_rank_path = {}
    for step in range(1, 7):
        future_position = position + step
        future_rank_path[str(step)] = _rank_series(momentum[12].iloc[future_position]).get(coin)
    for horizon in HORIZONS:
        future_position = position + horizon
        returns = closes.iloc[future_position] / closes.iloc[position] - 1.0
        future[ str(horizon)] = _finite(returns.get(coin))
        market_median = returns.median()
        future_residual[str(horizon)] = _finite(returns.get(coin) - market_median)
        future_rank[str(horizon)] = _rank_series(momentum[12].iloc[future_position]).get(coin)
        future_rank_improvement[str(horizon)] = (
            ranks.get(coin) - future_rank[str(horizon)]
            if ranks.get(coin) is not None and future_rank[str(horizon)] is not None
            else None
        )
        bucket = "top5" if (ranks.get(coin) or 999) <= 5 else "preleader"
        controls = []
        for control in closes.columns:
            if control in {coin, target}:
                continue
            control_rank = ranks.get(control)
            if control_rank is None:
                continue
            control_bucket = "top5" if control_rank <= 5 else "preleader"
            if control_bucket != bucket:
                continue
            control_trend = _finite(trend.iloc[position].get(control))
            if control_trend is None or control_trend < MIN_TREND:
                continue
            control_return = _finite(returns.get(control))
            if control_return is not None:
                controls.append(control_return - market_median)
        matched_control_residual[str(horizon)] = (
            float(statistics.median(controls)) if controls else None
        )
        future_frames = frames[coin].iloc[position + 1 : future_position + 1]
        entry_close = float(closes.iloc[position][coin])
        future_mfe[str(horizon)] = _finite(future_frames["High"].max() / entry_close - 1.0)
        future_mae[str(horizon)] = _finite(future_frames["Low"].min() / entry_close - 1.0)
    label = (route_labels or {}).get((position, coin), {})
    row = {
        "event_time": timestamp.isoformat(),
        "bar_index": int(position),
        "event_kind": kind,
        "coin": coin,
        "current_route30_target": target,
        "rank_12": ranks.get(coin),
        "momentum": {str(bars): _finite(momentum[bars].iloc[position].get(coin)) for bars in MOMENTUM_WINDOWS},
        "trend_42": _finite(trend.iloc[position].get(coin)),
        "volatility_42": _finite(volatility.iloc[position].get(coin)),
        "volume_ratio_24": vol_ratio,
        "btc_trend_42": _finite(btc_trend.iloc[position]),
        "market_breadth_42": _finite(market_breadth.iloc[position]),
        "sector_breadth_12": _finite(sector_breadth.iloc[position]) if sector_breadth is not None else None,
        "oi_change_7d_proxy": oi_change,
        "oi_z_30d_proxy": oi_z,
        "funding_rate_proxy": funding,
        "funding_z_30d_proxy": funding_z,
        "funding_percentile_30d_proxy": funding_percentile,
        "basis_pct_proxy": _finite(derivatives["basis_pct"].iloc[position].get(coin)),
        "price_change_3": price_change,
        "proxy_labels": {
            "new_risk_price_up_oi_up": price_change is not None and price_change > 0 and oi_change is not None and oi_change >= OI_CHANGE_THRESHOLD,
            "short_cover_price_up_oi_down": price_change is not None and price_change > 0 and oi_change is not None and oi_change <= -OI_CHANGE_THRESHOLD,
            "participation_volume_expansion": vol_ratio is not None and vol_ratio >= VOLUME_RATIO_THRESHOLD,
            "crowded_long_price_up_oi_up": price_change is not None and price_change > 0 and oi_change is not None and oi_change >= OI_CHANGE_THRESHOLD and funding_z is not None and funding_z >= FUNDING_Z_THRESHOLD,
        },
        "future_return": future,
        "future_residual_return": future_residual,
        "future_rank_12": future_rank,
        "future_rank_path_1_to_6": future_rank_path,
        "future_top5": {str(horizon): future_rank_path[str(horizon)] is not None and future_rank_path[str(horizon)] <= 5 for horizon in HORIZONS},
        "future_top1": {str(horizon): future_rank_path[str(horizon)] == 1 for horizon in HORIZONS},
        "time_to_top5_bars": next((step for step in range(1, 7) if future_rank_path[str(step)] is not None and future_rank_path[str(step)] <= 5), None),
        "time_to_top1_bars": next((step for step in range(1, 7) if future_rank_path[str(step)] == 1), None),
        "future_rank_improvement": future_rank_improvement,
        "future_mfe": future_mfe,
        "future_mae": future_mae,
        "matched_control_residual": matched_control_residual,
        "failure_class": label.get("failure_class"),
        "exit_reason": label.get("exit_reason"),
        "net_pnl_usd": label.get("net_pnl_usd"),
        "valid_features": bool(valid_features),
        "derivatives_are_proxy": True,
        "execution_authorized": False,
    }
    return row


def _summarize_events(events, *, event_kind=None, split=None):
    rows = [row for row in events if event_kind is None or row["event_kind"] == event_kind]
    if split is not None:
        rows = [row for row in rows if row["split"] == split]
    summary = {"events": len(rows), "horizons": {}}
    for horizon in HORIZONS:
        key = str(horizon)
        summary["horizons"][key] = {
            "raw_return": _metrics([row["future_return"][key] for row in rows]),
            "residual_return": _metrics([row["future_residual_return"][key] for row in rows]),
            "residual_excess_vs_matched": _metrics([
                row["future_residual_return"][key] - row["matched_control_residual"][key]
                for row in rows
                if row["future_residual_return"][key] is not None
                and row["matched_control_residual"][key] is not None
            ]),
            "rank_improvement": _metrics([
                row["future_rank_improvement"][key] for row in rows
            ]),
        }
    if event_kind == "route30_entry":
        failures = [row for row in rows if row.get("failure_class") == "initial_failure"]
        summary["initial_failure_count"] = len(failures)
        summary["initial_failure_rate"] = len(failures) / len(rows) if rows else None
    return summary


def run_study(data_path, derivatives_path, output_path, sector_map_path=None):
    frames = _load_frames(data_path, bars_per_fold=300)
    closes = pd.DataFrame({coin: frame["Close"] for coin, frame in frames.items()})
    derivatives, coverage = _derivative_features(derivatives_path, closes.index, list(closes.columns))
    sector_map = _load_sector_map(sector_map_path)
    labels = _load_route30_trade_labels(
        Path("data/research_artifacts/live38_route30_trade_attribution.json"), 300
    )
    events = build_event_ledger(
        frames,
        derivatives,
        sector_map=sector_map,
        route_labels=labels,
    )
    boundaries = {
        "discovery": int(len(closes) * 0.60),
        "confirmation": int(len(closes) * 0.80),
        "oos": len(closes),
    }
    for row in events:
        index = row["bar_index"]
        row["split"] = "discovery" if index < boundaries["discovery"] else "confirmation" if index < boundaries["confirmation"] else "oos"
    proxy_summaries = {}
    proxy_names = set()
    for row in events:
        proxy_names.update(name for name, value in row["proxy_labels"].items() if value)
    for name in sorted(proxy_names):
        subset = [row for row in events if row["proxy_labels"].get(name)]
        proxy_summaries[name] = {
            "all": _summarize_events(subset),
            "by_split": {split: _summarize_events(subset, split=split) for split in ("discovery", "confirmation", "oos")},
        }
    artifact = {
        "schema_version": 1,
        "decision": "measurement_only",
        "execution_authorized": False,
        "strategy": "route30_capital_formation_event_study",
        "data": {
            "price_path": str(data_path),
            "price_sha256": _sha256(data_path),
            "derivatives_path": str(derivatives_path),
            "derivatives_sha256": _sha256(derivatives_path),
            "price_venue": "Hyperliquid public candles",
            "derivatives_venue": "Bybit open interest plus Binance funding/basis proxy",
            "derivatives_are_not_hyperliquid_order_flow": True,
            "sector_map_path": str(sector_map_path) if sector_map_path else None,
            "sector_breadth_available": sector_map is not None,
            "derivatives_coverage": coverage,
        },
        "contract": {
            "decision_timeframe": "4h",
            "horizons_bars": list(HORIZONS),
            "event_cooldown_bars": EVENT_COOLDOWN_BARS,
            "route30_entry": "target changes in the causal Route30 selector",
            "preleader_candidate": "rank_12 > 5 and not current Route30 target",
            "oi_change_threshold": OI_CHANGE_THRESHOLD,
            "volume_ratio_threshold": VOLUME_RATIO_THRESHOLD,
            "funding_z_threshold": FUNDING_Z_THRESHOLD,
            "derivative_alignment": "last completed UTC day only",
            "known_fixture_oos_not_fresh": True,
        },
        "boundaries": boundaries,
        "event_counts": {
            "all": len(events),
            "route30_entry": sum(row["event_kind"] == "route30_entry" for row in events),
            "preleader_candidate": sum(row["event_kind"] == "preleader_candidate" for row in events),
        },
        "route30_summary": {
            split: _summarize_events(events, event_kind="route30_entry", split=split)
            for split in ("discovery", "confirmation", "oos")
        },
        "proxy_summaries": proxy_summaries,
        "events": events,
        "limitations": [
            "The fixture has already been inspected; the chronological oos section is diagnostic, not promotion OOS.",
            "OI, funding, and basis are cross-venue proxies and do not identify long versus short opening flow.",
            "Sector breadth is unavailable unless an explicit sector map is supplied.",
            "This artifact does not modify Route30, paper state, live config, or execution authorization.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(artifact, indent=2, sort_keys=True), encoding="utf-8")
    return artifact


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-path", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--derivatives-path", type=Path, default=DEFAULT_DERIVATIVES_PATH)
    parser.add_argument("--sector-map", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args(argv)
    artifact = run_study(args.data_path, args.derivatives_path, args.output, args.sector_map)
    print(json.dumps({
        "decision": artifact["decision"],
        "events": artifact["event_counts"],
        "route30_summary": artifact["route30_summary"],
        "output": str(args.output),
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

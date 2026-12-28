"""Research-only 5m liquidation-event study.

The input is a JSON/JSONL/CSV collection of UTC 5-minute bars with:
``timestamp``, ``coin``, ``close``, ``liquidation_long_usd`` and
``liquidation_short_usd``.  Timestamps are bar-close timestamps.  The
detector uses only the preceding 30 calendar days and never changes live or
paper configuration.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
from typing import Any


BAR_MS = 5 * 60 * 1000
LOOKBACK_MS = 30 * 24 * 60 * 60 * 1000
HORIZONS = ("5m", "15m", "30m", "1h")
HORIZON_MS = {"5m": BAR_MS, "15m": 3 * BAR_MS, "30m": 6 * BAR_MS, "1h": 12 * BAR_MS}
SIDES = {"long": ("liquidation_long_usd", -1), "short": ("liquidation_short_usd", 1)}


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def parse_timestamp(value: Any) -> int | None:
    number = _number(value)
    if number is not None:
        return int(number if number > 10**11 else number * 1000)
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return int(parsed.astimezone(timezone.utc).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def load_rows(path: str | Path) -> list[dict[str, Any]]:
    target = Path(path)
    if target.suffix.lower() == ".csv":
        with target.open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
    if target.suffix.lower() in {".jsonl", ".ndjson"}:
        return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
    payload = json.loads(target.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
        return payload["rows"]
    if isinstance(payload, dict):
        return [{"coin": coin, **bar} for coin, bars in payload.items() for bar in bars]
    raise ValueError("input must be a list, {rows: [...]}, or {coin: [...]} JSON")


def _percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * quantile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def normalize_rows(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by_coin: dict[str, list[dict[str, Any]]] = {}
    for raw in rows:
        timestamp = parse_timestamp(raw.get("timestamp", raw.get("time", raw.get("ts"))))
        close = _number(raw.get("close"))
        coin = str(raw.get("coin", "")).upper()
        if timestamp is None or close is None or close <= 0 or not coin:
            continue
        row = {"timestamp": timestamp, "close": close}
        for side, (field, _) in SIDES.items():
            row[side] = max(0.0, _number(raw.get(field)) or 0.0)
        by_coin.setdefault(coin, []).append(row)
    for coin in by_coin:
        by_coin[coin] = sorted({row["timestamp"]: row for row in by_coin[coin]}.values(), key=lambda row: row["timestamp"])
    return by_coin


def detect_events(by_coin: dict[str, list[dict[str, Any]]], *, percentile: float = 0.99, cooldown_ms: int = 60 * 60 * 1000) -> list[dict[str, Any]]:
    events = []
    for coin, rows in by_coin.items():
        last_event = -cooldown_ms
        for index, row in enumerate(rows):
            start = row["timestamp"] - LOOKBACK_MS
            history = rows[:index]
            history = [item for item in history if start <= item["timestamp"] < row["timestamp"]]
            if not history or row["timestamp"] - history[0]["timestamp"] < LOOKBACK_MS - BAR_MS:
                continue
            candidates = []
            for side, (field, shock_sign) in SIDES.items():
                values = [item[side] for item in history]
                threshold = _percentile(values, percentile)
                if row[side] > 0 and row[side] > threshold:
                    candidates.append((row[side], side, shock_sign, threshold))
            if not candidates or row["timestamp"] - last_event < cooldown_ms:
                continue
            amount, side, shock_sign, threshold = max(candidates)
            last_event = row["timestamp"]
            events.append({
                "coin": coin, "timestamp": row["timestamp"], "side": side,
                "shock_sign": shock_sign, "liquidation_usd": amount,
                "threshold_usd": threshold, "lookback_bars": len(history),
                "year": datetime.fromtimestamp(row["timestamp"] / 1000, tz=timezone.utc).year,
            })
    return events


def _outcome(event: dict[str, Any], rows: list[dict[str, Any]], index_by_time: dict[int, dict[str, Any]], horizon: str) -> dict[str, Any]:
    entry = rows[event["index"]]["close"]
    target = index_by_time.get(event["timestamp"] + HORIZON_MS[horizon])
    raw = ((target["close"] / entry) - 1.0) * 10000 if target else None
    reversion = raw * -event["shock_sign"] if raw is not None else None
    return {"raw_return_bps": raw, "reversion_return_bps": reversion, "available": reversion is not None}


def _summarize(rows: list[dict[str, Any]], value: str) -> dict[str, Any]:
    values = [row[value] for row in rows if row.get(value) is not None]
    return {"count": len(values), "mean_bps": mean(values) if values else None, "median_bps": median(values) if values else None,
            "p10_bps": _percentile(values, 0.10) if values else None, "p90_bps": _percentile(values, 0.90) if values else None,
            "positive_rate": sum(value > 0 for value in values) / len(values) if values else None}


def run_event_study(rows: list[dict[str, Any]], *, percentile: float = 0.99, cooldown_minutes: int = 60) -> dict[str, Any]:
    by_coin = normalize_rows(rows)
    events = detect_events(by_coin, percentile=percentile, cooldown_ms=cooldown_minutes * 60 * 1000)
    ledger = []
    for event in events:
        coin_rows = by_coin[event["coin"]]
        event["index"] = next(index for index, row in enumerate(coin_rows) if row["timestamp"] == event["timestamp"])
        index_by_time = {row["timestamp"]: row for row in coin_rows}
        event["outcomes"] = {horizon: _outcome(event, coin_rows, index_by_time, horizon) for horizon in HORIZONS}
        ledger.append(event)
    summaries = {}
    for side in SIDES:
        side_events = [event for event in ledger if event["side"] == side]
        summaries[side] = {horizon: _summarize([event["outcomes"][horizon] for event in side_events], "reversion_return_bps") for horizon in HORIZONS}
    return {"research_id": "liquidation_mean_reversion_v1", "decision": "HOLD" if len(ledger) < 30 else "KEEP-RESEARCH",
            "parameters": {"bar_interval": "5m", "lookback_days": 30, "threshold_percentile": percentile, "cooldown_minutes": cooldown_minutes,
                           "horizons": list(HORIZONS), "event_rule": "side amount > strict prior 99th percentile; if both sides qualify, larger side wins"},
            "counts": {"input_rows": len(rows), "usable_coins": len(by_coin), "events": len(ledger), "complete_1h_events": sum(event["outcomes"]["1h"]["available"] for event in ledger)},
            "coverage": {"coins": sorted(by_coin), "years": sorted({event["year"] for event in ledger})}, "by_side": summaries, "events": ledger}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", default="data/research/liquidation_mean_reversion_v1")
    parser.add_argument("--percentile", type=float, default=0.99)
    parser.add_argument("--cooldown-minutes", type=int, default=60)
    args = parser.parse_args(argv)
    report = run_event_study(load_rows(args.input), percentile=args.percentile, cooldown_minutes=args.cooldown_minutes)
    output = Path(args.output); output.mkdir(parents=True, exist_ok=True)
    (output / "event_study_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (output / "event_ledger.jsonl").write_text("\n".join(json.dumps(event, sort_keys=True) for event in report["events"]) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("research_id", "decision", "counts", "coverage")}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

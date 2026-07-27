"""Run a small predeclared combination check after Fib baseline screening."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.data import load_historical_data
from run_trend_pullback_fib_optimization import BASELINE, WINDOWS, run_one


COMBINATIONS = (
    ("fib0236_swing_low", {"fib_ratio": 0.236, "stop_mode": "swing_low"}),
    ("fib0236_rr", {"fib_ratio": 0.236, "exit_mode": "rr"}),
    ("fib0236_bullish", {"fib_ratio": 0.236, "entry_confirmation": "bullish"}),
    (
        "fib0236_swing_low_rr",
        {"fib_ratio": 0.236, "stop_mode": "swing_low", "exit_mode": "rr"},
    ),
    (
        "fib0236_swing_low_bullish",
        {"fib_ratio": 0.236, "stop_mode": "swing_low", "entry_confirmation": "bullish"},
    ),
    (
        "fib0236_tolerance015_swing_low",
        {"fib_ratio": 0.236, "fib_tolerance": 0.015, "stop_mode": "swing_low"},
    ),
)


def main():
    data_map = load_historical_data(ROOT / "data/clean_room/hyperliquid_4h_current.json")
    rows = []
    for name, overrides in COMBINATIONS:
        parameters = {**BASELINE, **overrides}
        metrics = [run_one(data_map, parameters, window) for window in WINDOWS]
        rows.append({"name": name, "parameters": parameters, "windows": metrics})
        print(name, "; ".join(f"{m['window']}:{m['net_pnl_pct']:+.1f}%/{m['max_drawdown_pct']:.1f}%/{m['trades']}t" for m in metrics))
    output = ROOT / "data/research_artifacts/trend_pullback_fib_combinations_2026-07-27.json"
    output.write_text(json.dumps({"matrix_type": "predeclared_combinations", "rows": rows}, indent=2), encoding="utf-8")
    print(f"Saved {len(rows)} combinations to {output}")


if __name__ == "__main__":
    main()

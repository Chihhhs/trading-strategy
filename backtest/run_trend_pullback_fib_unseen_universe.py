"""Check selected Fib variants on coins excluded from the optimization universe."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.data import load_historical_data
from run_trend_pullback_fib_optimization import BASELINE, WINDOWS, run_one


UNSEEN_COINS = ("AAVE", "NEAR", "ONDO", "UNI", "kBONK")
VARIANTS = {
    "baseline": BASELINE,
    "fib0236_rr": {**BASELINE, "fib_ratio": 0.236, "exit_mode": "rr"},
    "fib0236_swing_low_rr": {
        **BASELINE,
        "fib_ratio": 0.236,
        "stop_mode": "swing_low",
        "exit_mode": "rr",
    },
}


def main():
    data_map = load_historical_data(ROOT / "data/clean_room/hyperliquid_4h_current.json")
    rows = []
    for name, parameters in VARIANTS.items():
        metrics = [run_one(data_map, parameters, window, coins=UNSEEN_COINS) for window in WINDOWS]
        rows.append({"name": name, "windows": metrics})
        print(name, "; ".join(f"{m['window']}:{m['net_pnl_pct']:+.1f}%/{m['max_drawdown_pct']:.1f}%/{m['trades']}t" for m in metrics))
    output = ROOT / "data/research_artifacts/trend_pullback_fib_unseen_universe_2026-07-27.json"
    output.write_text(json.dumps({"coins": UNSEEN_COINS, "rows": rows}, indent=2), encoding="utf-8")
    print(f"Saved unseen-universe validation to {output}")


if __name__ == "__main__":
    main()

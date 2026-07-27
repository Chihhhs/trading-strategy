"""Run the predeclared research matrix for the 4H Fib pullback strategy."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from trading_strategy.backtest.data import load_historical_data
from trading_strategy.backtest.portfolio import PortfolioBacktester
from trading_strategy.backtest.types import BacktestConfig


COINS = ("BTC", "ETH", "SOL", "SUI", "XRP")
WINDOWS = (1200, 2400, 4800)
SCREEN_WINDOW = 2400
BASELINE = {
    "fib_ratio": 0.382,
    "fib_tolerance": 0.005,
    "stop_pct": 0.02,
    "stop_mode": "fixed_pct",
    "trend_mode": "ema_and_slope",
    "entry_confirmation": "touch",
    "exit_mode": "pivot_break",
    "rr_multiple": 3.0,
}


def run_one(data_map, parameters, window, *, coins=COINS):
    config = BacktestConfig(
        coins=tuple(coins),
        strategy="trend_pullback_fib",
        strategy_parameters={"timeframe": "4h", **parameters},
        max_days=window,
        initial_capital=1000.0,
        leverage=1.0,
        risk_pct=0.01,
        max_positions=3,
        min_bars=130,
        fee_bps=4.5,
        slippage_bps=2.0,
        btc_filter_enabled=False,
    )
    result = PortfolioBacktester(config=config).run(data_map)
    summary = result.portfolio
    return {
        "window": window,
        "trades": summary["trades"],
        "net_pnl_pct": summary["total_pnl_pct"],
        "gross_pnl_pct": summary["gross_pnl_pct"],
        "cost_pct": summary["total_cost_pct"],
        "max_drawdown_pct": summary["max_drawdown"],
        "avg_hold_bars": summary["avg_hold_bars"],
        "exit_reason_counts": summary["exit_reason_counts"],
        "coin_contributions": {row.coin: row.total_pnl for row in result.coin_results},
    }


def candidate_rows(data_map):
    rows = []
    dimensions = {
        "fib_ratio": (0.236, 0.300, 0.382, 0.500, 0.618),
        "fib_tolerance": (0.0025, 0.005, 0.01, 0.015),
        "stop_pct": (0.01, 0.015, 0.02, 0.025, 0.03),
        "stop_mode": ("fixed_pct", "atr", "swing_low"),
        "trend_mode": ("price_ema", "slope", "ema_and_slope"),
        "entry_confirmation": ("touch", "close_reclaim", "bullish"),
        "exit_mode": ("pivot_break", "rr"),
    }
    candidates = [("baseline", BASELINE)]
    for key, values in dimensions.items():
        for value in values:
            candidate = dict(BASELINE)
            candidate[key] = value
            candidates.append((f"{key}={value}", candidate))
    screened = []
    for name, parameters in candidates:
        metric = run_one(data_map, parameters, SCREEN_WINDOW)
        screened.append({"name": name, "parameters": parameters, "screen": metric})
    screened.sort(key=lambda row: (
        row["screen"]["net_pnl_pct"],
        -row["screen"]["max_drawdown_pct"],
        row["screen"]["trades"],
    ), reverse=True)
    for row in screened[:8]:
        metrics = [run_one(data_map, row["parameters"], window) for window in WINDOWS]
        rows.append({"name": row["name"], "parameters": row["parameters"], "windows": metrics})
    return rows, screened


def score(row):
    metrics = row["windows"]
    positive_windows = sum(item["net_pnl_pct"] > 0 for item in metrics)
    median_net = sorted(item["net_pnl_pct"] for item in metrics)[1]
    median_dd = sorted(item["max_drawdown_pct"] for item in metrics)[1]
    return positive_windows, median_net, -median_dd, sum(item["trades"] for item in metrics)


def main():
    data_path = ROOT / "data/clean_room/hyperliquid_4h_current.json"
    output_path = ROOT / "data/research_artifacts/trend_pullback_fib_optimization_2026-07-27.json"
    data_map = load_historical_data(data_path)
    rows, screened = candidate_rows(data_map)
    ranked = sorted(rows, key=score, reverse=True)
    payload = {
        "strategy": "trend_pullback_fib",
        "fixture": str(data_path.relative_to(ROOT)),
        "coins": COINS,
        "windows": WINDOWS,
        "costs": {"fee_bps": 4.5, "slippage_bps": 2.0},
        "matrix_type": "one_factor_ablation",
        "candidate_count": len(screened),
        "screen_window": SCREEN_WINDOW,
        "screening": screened,
        "ranking": ranked,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    for row in ranked[:15]:
        values = ", ".join(f"{m['window']}:{m['net_pnl_pct']:+.1f}%/{m['max_drawdown_pct']:.1f}%/{m['trades']}t" for m in row["windows"])
        print(f"{row['name']}: {values}")
    print(f"Saved {len(rows)} candidates to {output_path}")


if __name__ == "__main__":
    main()

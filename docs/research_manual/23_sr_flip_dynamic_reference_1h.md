# S/R Flip Retest Dynamic Reference, 1h

Status: research-only. `execution_authorized=false`.

This study treats S/R Flip Retest as the only setup and evaluates one factor
at a time: baseline retest, direction-aligned market trend, breakout strength,
volatility state, cross-symbol breadth, and retest quality. Fibonacci is not an
entry factor in this experiment.

Run:

```powershell
$env:PYTHONPATH = "src"
python backtest/sr_flip_dynamic_reference_study.py --data-path data/historical_prices/binance_1h_240d_live_38coins.json --output data/research_artifacts/sr_flip_dynamic_reference_1h.json
```

The detector uses confirmed pivots, causal ATR, a single event per breakout
level, next-bar-open fills, 4.5 bps fee, 2 bps slippage, a fixed stop and 2R
target. It reports gross/net proxy outcomes, R, turnover, cost drag, MFE/MAE,
drawdown, exit reasons, direction and symbol breakdowns, plus a clustered
bootstrap interval.

The result remains research-only even when a variant passes its local OOS
checks. A longer untouched OOS replay, paper review, and live-safety review are
separate decisions.

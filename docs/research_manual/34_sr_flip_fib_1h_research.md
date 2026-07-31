# S/R Flip + Fibonacci Pullback, 1h research-only study

Status: implementation and smoke-study stage. `execution_authorized=false`.

The primary fixture is `data/historical_prices/binance_1h_240d_live_38coins.json`.
The detector uses confirmed 3-bar pivots, causal 14-bar ATR, a 0.1 ATR breakout
buffer, 0.25 ATR level tolerance, one breakout-level event, and a 12-bar
retest window. Fibonacci is a descriptive confluence condition; it is not an
independent entry signal.

Use:

```powershell
$env:PYTHONPATH = "src"
python backtest/sr_flip_fib_event_study.py --data-path data/historical_prices/binance_1h_240d_live_38coins.json --output data/research_artifacts/sr_flip_fib_1h_event_study.json
python backtest/sr_flip_fib_backtest.py --data-path data/historical_prices/binance_1h_240d_live_38coins.json --output data/research_artifacts/sr_flip_fib_1h_backtest.json
```

The output is evidence only. It must not be wired into paper/live strategy
configuration until a separately reviewed, cost-adjusted untouched OOS study
passes the sample, concentration, robustness, and no-lookahead gates.

## Initial smoke result

The fixture QA passed for all 38 symbols: 5,760 bars per symbol and zero
non-1h gaps. The initial event counts were A/B/C/D/E = 22,882 / 16,884 /
4,168 / 4,011 / 3,444. These are detector counts, not trade counts.

The fixed-cost replay produced 2,202 S/R+Fib trades and 1,785
S/R+Fib+confirmation trades. Their preliminary final-OOS average R was
negative in this replay; this is not a promotion result, but it is recorded as
research evidence. Both artifacts explicitly set `research_only=true` and
`execution_authorized=false`.

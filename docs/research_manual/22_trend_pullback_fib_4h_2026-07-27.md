# 4H Trend Pullback Fib Baseline — 2026-07-27

## Contract

This is a research-only implementation of the supplied `4H_Trend_Pullback_Fib_Strategy.md`:

- 4H bars, long-only.
- `Close > EMA120` and `EMA120[t] > EMA120[t-5]`.
- Causal Pivot High/Low confirmation with three bars on each side.
- Latest confirmed low-to-high swing; entry at Fib 0.382 on the first ±0.5% touch.
- Fixed 2% stop from the Fib limit entry.
- After entry, exit when a confirmed post-entry Pivot Low is broken by a 4H close.
- OHLC ambiguity is conservative: the entry is filled at the Fib price, while a same-bar entry/stop event is not retroactively inferred.

The implementation is `trend_pullback_fib`; it is not wired into paper or live configuration.

## Result

Command:

```text
python backtest/backtest_runner.py run --experiment experiments/trend_pullback_fib_4h.json
```

Fixture: `data/clean_room/hyperliquid_4h_current.json`, five coins (`BTC`, `ETH`, `SOL`, `SUI`, `XRP`), 4.5 bps fee, 2 bps slippage, 1% risk per trade, max three positions.

| Window | Trades | Net PnL | Max DD | Costs | Exit mix |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1200 bars | 15 | -17.6% | 16.2% | 0.9% | 12 SL, 3 EOD |
| 2400 bars | 35 | -35.8% | 36.1% | 1.9% | 29 SL, 3 PivotLow, 3 EOD |
| 4800 bars | 28 | -31.6% | 32.9% | 1.5% | 25 SL, 3 EOD |

## Decision

Implementation and adapter tests pass, but the candidate fails the cost-aware research gate: all three windows are net negative, drawdown is high in the longer windows, and win rate is below 10%. Keep this as negative research evidence. Do not promote to paper/live, change live config, or tune on this inspected fixture. Any follow-up requires a newly fingerprinted OOS boundary and a predeclared comparison against the canonical live-like Trend baseline.


## Optimization replay

The full one-factor screening tested 26 candidates at 2400 bars across Fib ratio, tolerance, fixed/ATR/structure stop, EMA trend filter, entry confirmation, and pivot/RR exit. The strongest screen was Fib 0.236 at +0.3% net PnL, but it was not stable across windows (`-9.3%`, `+0.3%`, `-34.2%`).

Predeclared combinations were then tested across all three windows:

| Variant | 1200 bars | 2400 bars | 4800 bars |
| --- | ---: | ---: | ---: |
| Fib 0.236 + fixed RR | +6.5% | +13.5% | +90.6% |
| Fib 0.236 + Swing Low + fixed RR | -4.7% | -6.7% | -1.9% |
| Fib 0.236 + bullish confirmation | -8.5% | +6.5% | -30.1% |

The apparent Fib 0.236 + fixed RR improvement is concentrated in the original five-coin fixture: its contributions include ETH `+108.67/+152.23/+287.85` and SUI `-24.25/-27.29/+291.49` across the three windows. On the five coins excluded from optimization (`AAVE`, `NEAR`, `ONDO`, `UNI`, `kBONK`), it returned `-11.6%`, `-18.5%`, and `-37.1%`; the Swing Low + RR variant returned `-8.6%`, `-6.0%`, and `-3.1%`.

These are diagnostic and cross-universe checks, not a valid forward OOS promotion result. The optimized candidate remains research-only and no paper/live wiring is authorized.

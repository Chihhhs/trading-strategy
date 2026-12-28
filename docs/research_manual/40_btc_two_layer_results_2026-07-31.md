# BTC Two-Layer Research Results

Artifact: `data/research_artifacts/btc_two_layer_research_2026-07-31.json`

This is a research-only replay. `research_only=true` and
`execution_authorized=false`; no paper/live path was changed.

## Frozen data contract

- BTC 15m Binance OHLCV, 8,640 bars, 2026-04-11 through 2026-07-10.
- SHA-256: `a976b4613cdf022ccc6a42c79ec5eb469dcc246178320c52b80d9947340cefd4`.
- Complete UTC aggregation to 1h/4h/1d; chronological 60/20/20 split.
- 4.5 bps fee + 2 bps slippage per side.
- 5m was not available. OI/funding were not used in phase 1.

## OOS comparison

| Entry / target | Baseline trades | Baseline net R / exp R | Baseline win / DD R | Filtered trades | Filtered net R / exp R | Filtered win / DD R |
|---|---:|---:|---:|---:|---:|---:|
| 15m S/R, 1.5R | 143 | -17.59 / -0.123 | 38.5% / -34.90 | 38 | -7.87 / -0.207 | 34.2% / -12.27 |
| 15m S/R, 2R | 143 | -20.99 / -0.147 | 32.2% / -40.90 | 38 | -13.37 / -0.352 | 23.7% / -17.78 |
| 15m False Breakout, 1.5R | 130 | -72.76 / -0.560 | 25.4% / -72.95 | 24 | -8.27 / -0.345 | 33.3% / -12.63 |
| 15m False Breakout, 2R | 130 | -86.26 / -0.664 | 17.7% / -86.89 | 24 | -10.28 / -0.428 | 25.0% / -14.09 |
| 1h S/R, 1.5R | 35 | +2.35 / +0.067 | 45.7% / -8.87 | 7 | +2.81 / +0.401 | 57.1% / -2.02 |
| 1h S/R, 2R | 35 | +4.70 / +0.134 | 42.9% / -8.37 | 7 | +4.81 / +0.687 | 57.1% / -2.02 |
| 1h False Breakout, 1.5R | 33 | -13.76 / -0.417 | 27.3% / -14.03 | 3 | +1.67 / +0.557 | 66.7% / -1.19 |
| 1h False Breakout, 2R | 33 | -12.26 / -0.372 | 24.2% / -13.03 | 3 | +2.67 / +0.891 | 66.7% / -1.19 |

## Breakdown and concentration

The 15m S/R baseline was negative in both OOS months: June -26.92R and
July +9.32R at 1.5R. Its filtered OOS was 36 trades in June (-8.21R) and
only 2 trades in July (+0.34R). The 15m False Breakout baseline was negative
in both June and July and had a stop-dominated exit distribution.

The positive 1h S/R baseline was not stable: at 2R, June was -4.50R and July
was +9.20R. The filtered result had only 7 trades, all short, all in June;
its maximum absolute share was 100% for direction, regime, and month. The 1h
False Breakout filtered positives were only 3 short trades in June, also 100%
concentrated by those dimensions.

The regime filter therefore improved drawdown mainly by removing trades, not by
demonstrating a robust directional edge. Strict agreement of 4h and 1d also
produced no long filtered OOS trades in this fixture. The apparent positive
1h filtered numbers fail the minimum-sample and concentration checks.

## Decision

`RESEARCH_ONLY / INCONCLUSIVE`. No setup passes a promotion-like evidence bar.
The 15m baselines fail after costs; the 1h positives are underpowered and
concentrated; False Breakout Reclaim is weaker than S/R at 15m and only looks
positive after reducing to three trades at 1h.

## Single next direction

Obtain a fresh point-in-time BTC 5m fixture and repeat this unchanged contract,
adding 5m only. Do not add OI, funding, order flow, or parameter search until
the two entry definitions have a sufficiently powered, non-concentrated OOS
comparison.

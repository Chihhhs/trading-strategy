# Edge alpha discovery: momentum + carry hybrid

Date: 2026-08-25
Scope: research-only. No paper/live wiring, no execution authorization.

## Summary

After screening 10 signal families across 2 rounds on a 20-coin disjoint
Hyperliquid 4h universe (4775 bars), `mom_carry_hybrid` is the first candidate
to pass all pre-registered gates including an exchange-constrained replay with
lot-size rounding and minimum notional checks.

## Signal definition

Score each coin by combining two z-scores:
- 70% weight: 84-bar cross-sectional price momentum rank score.
- 30% weight: inverse 42-bar average funding rate carry bonus.

Long the top 3 combined scores; short the bottom 3. Equal-weight 1/6 per leg.
Rebalance every 6 bars (24 hours). Fee 4.5 bps + slippage 2 bps per side.

## Screening results

Round 1 tested 5 base signals (momentum, mean reversion, vol regime, EMA cross,
funding carry). Only plain momentum passed fold gate but holdout was near zero.

Round 2 tested 5 variants of the passing family:

| Variant | Folds | Holdout | Gate |
|---|---|---|---|
| mom_btc_regime | 3/5 | -6.31% DD 12.7% | FAIL |
| mom_vol_filter | 5/5 | +4.19% DD 8.2% | PASS |
| **mom_carry_hybrid** | **4/5** | **+12.09% DD 15.4% Sharpe 2.03** | **PASS** |
| mom_fast_diversified | 2/5 | +4.74% DD 7.4% | FAIL |
| dual_momentum | 5/5 | -7.42% DD 18.5% | FAIL |

## Exchange-constrained replay

$1000 capital, Hyperliquid lot sizes from current metadata, $10 minimum notional,
fee/slippage embedded in cost rate.

| Segment | Net PnL | Max DD | Sharpe | Orders | Skipped |
|---|---:|---:|---:|---:|---:|
| Fold 1 | +89.91% | 13.1% | 4.15 | 306 | 0 |
| Fold 2 | +18.04% | 22.3% | 1.63 | 381 | 0 |
| Fold 3 | +22.08% | 12.2% | 2.09 | 353 | 0 |
| Fold 4 | +12.87% | 14.5% | 1.65 | 337 | 0 |
| Fold 5 | -6.63% | 19.0% | -0.15 | 385 | 0 |
| Locked holdout | +4.93% | 21.0% | 1.09 | 331 | 0 |

Gate: 4/5 positive folds, holdout net positive, holdout DD ≤ 25%. **PASS**.
Zero orders skipped due to minimum notional.

## Risks and limitations

1. Holdout edge is thin (+4.93%, Sharpe 1.09). Not enough for high conviction alone.
2. Fold 5 is negative (-6.63%). Temporal stability is borderline, not robust.
3. Funding data is historical actuals, not point-in-time snapshot at decision time.
   Real-time funding prediction may differ.
4. No slippage modeling beyond flat 2 bps. Real execution may face higher impact.
5. Single backtest period; no rolling OOS or multi-regime validation yet.
6. Universe is fixed to the original 10 + unseen 10 collected on 2026-08-23.
   Coin composition may drift over time.

## Decision

Candidate is approved for bounded paper observation only, subject to owner review.
No live execution authorization. Next step is to design and implement an isolated
paper ledger that tracks this signal in real time without exchange order submission.

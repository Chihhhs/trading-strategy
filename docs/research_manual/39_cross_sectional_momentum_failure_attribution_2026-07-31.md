# Cross-sectional momentum 4h failure attribution

Date: 2026-07-31  
Scope: research only; `execution_authorized=false`  
Contract: 84-bar lookback, 6-bar rebalance, top 3 long / bottom 3 short, seven cohorts, equal-weight market-neutral sizing, 4.5 bps fee, 2.0 bps slippage.

## Decision

`cross_sectional_momentum_4h` is rejected as a portable hypothesis. The unseen-universe QA passed, but the locked holdout was negative and temporal/rolling stability failed. The evidence supports falsification of transportability, not a case for parameter rescue.

## Evidence

| Measure | Original | Unseen | Interpretation |
|---|---:|---:|---|
| Net exchange replay | 16.3215% | -5.5278% | Sign reversal after costs |
| Locked holdout net | 16.0970% | -5.9976% | Unseen gate fails |
| Max drawdown | 7.4332% | 14.0358% | Worse, but below the 25% ceiling |
| Positive temporal folds | 4/5 | 2/5 | Temporal gate fails |
| Normal rolling positive windows | 24/30 | 14/30 | Rolling stability fails |
| Stressed rolling positive windows | 24/30 | 13/30 | Stress stability fails |
| Turnover | 18.5161x | 18.2597x | Not the main difference |
| Submitted orders | 651 | 648 | Similar activity |
| Mean cross-sectional dispersion | 98.06 bps | 109.67 bps | Failure is not explained by low dispersion |
| Mean coin annualized volatility | 91.86% | 98.20% | Unseen is noisier |
| Mean pairwise correlation | 0.671 | 0.637 | Unseen has less common-factor structure |
| Rank autocorrelation | 0.8703 | 0.8711 | Rank persistence is effectively unchanged |
| Pooled funding mean | 0.1109 bps | 0.0679 bps | Less favorable unseen funding |
| Pooled funding stdev | 0.2875 bps | 0.4060 bps | More variable unseen funding |

The unseen snapshot was collected on a later date than the original volume snapshot, so the liquidity comparison is medium-confidence rather than a same-day causal comparison. The original day-notional median was about 23.40M versus 3.97M unseen, an approximately 83% lower unseen median. This is a material execution/liquidity composition difference, not a strategy-rule change.

### PnL decomposition

Original exchange replay price PnL was +176.8084 units, funding PnL -1.5576, and fees -12.0355. Unseen price PnL was -41.0930, funding PnL -2.3165, and fees -11.8688. The sign reversal is therefore overwhelmingly in price PnL; funding is a secondary drag, not the primary explanation.

Original positive contribution was concentrated in the top three coins at 65.97% of positive contribution; the largest individual positive was kBONK at 86.34 units. Unseen positive contribution was more concentrated: WLD contributed 43.04% of positive contribution and the top three contributed 81.65%. Unseen losses were dominated by ENA (-102.25 units), TAO (-54.88), and AVAX (-31.17); ENA alone represented 49.14% of absolute negative contribution. This is coin concentration, but not a single-winner explanation: the aggregate negative contribution exceeded the aggregate positive contribution.

The same fixed 720-bar windows show an important regime interaction. Original fold 2 had a +102.50% market move and the strategy returned +59.36% there; original performance was also positive in several down-market folds. Unseen fold 2 had only a +16.25% market move and returned +59.36%, while unseen fold 5 had a -54.73% market move and returned -2.11%. The evidence indicates sample/regime interaction, but does not prove that market direction alone caused the failure. Top-ten positive bars were 13.86% of original positive bar PnL versus 17.06% unseen; this is increased time concentration, not evidence of one isolated event.

## Failure attribution

1. **Primary: universe composition and liquidity transport failure — medium/high confidence.** The unseen universe is materially less liquid by the only available selection snapshot, while order count and turnover are similar. Equal-weight notionals therefore face a different implementation/noise environment. The cost-aware replay failed even though the fee/slippage contract was unchanged.

2. **Primary: coin-level loss concentration — high confidence.** A small set of unseen coins, especially ENA and TAO, generated losses larger than the WLD-led winners. This explains the negative aggregate price PnL and is directly visible in the fixed replay attribution.

3. **Contributing: higher volatility and weaker common structure — medium confidence.** Unseen coins have higher average volatility, slightly lower pairwise correlation, and slightly higher dispersion. More dispersion did not produce better rank returns; it may have represented noisier/idiosyncratic movement rather than cleaner persistent leadership.

4. **Contributing: funding distribution/regime interaction — medium/low confidence.** Unseen funding is lower on average, more variable, and less often positive, but the funding difference is too small to explain the roughly 57.9-unit price-PnL gap. It is a contributor to after-cost failure, not the primary cause.

5. **Possible external-validity/sample effect — medium confidence.** The original and unseen universes were selected from different current-day volume snapshots. The original result may therefore reflect a favorable composition and market history rather than a universal cross-sectional effect. This is a sampling explanation, not evidence that the strategy should be retuned.

## Ranked, independently testable hypotheses

1. **Liquidity/impact hypothesis.** Mechanism: lower-liquidity coins turn the same nominal contract into a noisier and more costly realized portfolio. Variables: day-notional volume, spread/depth or realized impact, skipped orders, turnover, coin-level net PnL. Required data: historical execution-quality/depth data or a pre-registered conservative impact proxy. Prediction: negative contribution and cost drag increase monotonically toward lower liquidity, and the unseen/original gap narrows only when measured impact is held constant. Minimum test: fixed-contract coin-by-coin and fold-by-fold attribution with matched impact buckets; no parameter changes.

2. **Rank signal-to-noise hypothesis.** Mechanism: higher idiosyncratic volatility produces larger cross-sectional moves without more reliable 14-day rank continuation. Variables: fixed rank, next 6-bar/24-bar return, rank reversal, volatility, rank-spread expectancy. Required data: existing OHLCV bars. Prediction: unseen rank spreads have lower or negative forward expectancy conditional on volatility despite similar rank persistence. Minimum test: pre-registered event study of the existing ranks over five temporal folds and the locked holdout.

3. **Universe correlation/beta hypothesis.** Mechanism: lower correlation and a different beta mix change the residual factor exposure of equal-weight long/short ranks. Variables: market beta, long/short sleeve beta, pairwise correlation, market and cohort returns. Required data: existing OHLCV bars and the fixed replay ledger. Prediction: failed unseen folds coincide with adverse residual beta or cohort exposure, while original positive folds show a more favorable common-factor structure. Minimum test: fixed-weight factor decomposition by fold; no new trading filter.

4. **Funding interaction hypothesis.** Mechanism: more variable and less favorable funding erodes a price edge in particular coins or regimes. Variables: funding PnL by coin/fold, funding sign, price PnL before funding, after-cost PnL. Required data: existing funding files and replay ledger. Prediction: removing funding from the accounting materially improves unseen fold signs, or the drag is concentrated in a small set of coin/regime cells. Minimum test: accounting-only decomposition of the already-run fixed replay, followed by a pre-registered matched event study if warranted.

5. **Snapshot/survivorship hypothesis.** Mechanism: current-volume selection at one date produces a favorable original sample that is not representative. Variables: point-in-time volume ranks, listing age, delisting/activation status, universe membership, fixed-contract fold returns. Required data: archived point-in-time universe and volume snapshots. Prediction: a second independently selected disjoint snapshot shows similarly unstable signs, falsifying portability; a repeated positive result would be evidence against this attribution, not permission to optimize. Minimum test: one pre-registered additional disjoint snapshot with the unchanged contract.

## Recommended next experiment

Do one diagnostic-only, pre-registered replay using the existing two datasets: compute the fixed rank-spread forward-return event study by coin liquidity bucket, volatility bucket, correlation/beta bucket, funding sign, and temporal fold. Keep the strategy contract and all parameters unchanged. The decision question is whether the unseen failure is explained by measurable composition/implementation differences; if no bucket or decomposition explains it, retain the simpler conclusion that the hypothesis is not portable. Do not search for a new parameter set or connect the result to paper/live execution.

No strategy promotion is recommended. `execution_authorized=false`; Route30, paper, live, and execution code were not modified.

# Cross-sectional momentum failure-attribution replay

Date: 2026-08-23
Scope: diagnostic-only research. No parameter search, strategy wiring, paper/live state change, or execution authorization.
Contract: unchanged 84-bar lookback, 6-bar rebalance, long-3/short-3, seven overlapping cohorts, 4.5 bps fee and 2.0 bps slippage per side.

## Status: BLOCKED BEFORE FULL COMPARISON

**Update (same day): the missing unseen dataset was recollected and QA passed.
The full comparison replay has now completed.**

## Updated status: COMPLETE, DIAGNOSTIC ONLY

- QA checks passed for ten disjoint coins, 5,000 common 4h bars, identical
  timestamps, no duplicate timestamps, no non-4h gaps, complete funding through
  the final bar, active metadata, and zero overlap with the original universe.
- Universe: ADA, BNB, CRV, DOGE, ENA, ETHFI, KPEPE, LINK, TAO, ZRO.
- The detailed JSON artifact was archived during the 2026-08 cleanup; this report preserves its reviewable findings.

### Full fixed-contract replay

| Dataset | Segment | Net PnL | Max DD |
|---|---|---:|---:|
| Original | Fold 1 | +7.91% | 8.54% |
| Original | Fold 2 | +13.21% | 19.99% |
| Original | Fold 3 | -9.76% | 14.06% |
| Original | Fold 4 | +23.64% | 6.83% |
| Original | Fold 5 | +10.04% | 6.68% |
| Original | Locked holdout | +16.51% | 6.96% |
| Unseen | Fold 1 | -19.68% | 25.85% |
| Unseen | Fold 2 | +31.51% | 13.76% |
| Unseen | Fold 3 | +15.04% | 10.80% |
| Unseen | Fold 4 | +22.26% | 6.39% |
| Unseen | Fold 5 | +3.42% | 12.60% |
| Unseen | Locked holdout | -29.50% | 31.62% |

The unseen locked holdout is decisively negative with worse drawdown. Its
development folds are also highly uneven: one fold loses 19.68%, while another
makes 31.51%. This confirms poor temporal stability in addition to holdout
failure.

### Attribution findings

1. **Price PnL remains the dominant explanation; funding is secondary.**
   Original locked holdout price PnL is +179.21 versus funding -1.49. Unseen
   locked holdout price PnL is -282.72 versus funding -0.03. Funding does not
   explain the sign reversal.
2. **High-volatility exposure explains much of the unseen loss.** Across all
   unseen folds and holdout, high-volatility cells contribute approximately
   -227.85 net units; low-volatility cells contribute approximately +138.36.
   Original high-volatility cells are also negative at about -81.19, but are
   offset by stronger low-volatility contribution.
3. **Universe composition and coin concentration dominate.** ZRO contributes
   roughly -242.41 net units across unseen segments; CRV contributes roughly
   +288.57. The original side is similarly concentrated around NEAR (-152.22)
   and AAVE (+166.95). This supports the prior conclusion that the hypothesis
   is not portable rather than identifying a tunable filter.
4. **Liquidity buckets do not produce a monotonic transport failure in this
   particular pair of snapshots.** The unseen high-liquidity tercile is negative
   while its low/medium cells are positive. Therefore the earlier liquidity
   narrative remains plausible historically, but this diagnostic does not prove
   a monotonic impact mechanism.
5. **Forward event study agrees.** At 24-bar horizon, original rank-spread
   return sums to +2.1600 versus unseen +1.2888, but excess-versus-benchmark
   sums are -0.1641 and -0.4489 respectively. After entry costs, both datasets
   are strongly negative; unseen is slightly worse.

## Final decision

No promotion, no parameter rescue, no paper/live wiring, and no execution
authorization. The unchanged contract fails the unseen locked holdout and
temporal-stability expectations. The evidence strengthens rejection as a
portable hypothesis.

## Prior data-gap note

Before recollection, the unseen fixture and funding manifest were absent from
the cloned workspace, excluded by `data/clean_room/`, and absent from Git
history. The replacement was collected only after all local backups, archives,
remote refs, stashes, and unreachable Git objects were checked. The original
fixture and funding were present during the replay but were removed from the
tracked repository during the 2026-08 archival cleanup.

At that time, the unseen fixture and funding manifest were absent from the
cloned workspace, excluded by `data/clean_room/`, and had no commit in Git
history. The replay remained fail-closed until the artifacts were recollected
with the same point-in-time contract.

## Diagnostic tooling

`backtest/run_momentum_failure_attribution.py` replays the frozen experiment on
five development folds plus the locked holdout. It records actual portfolio
positions at each position event, then attributes realized price/funding PnL by
coin, side, liquidity tercile, volatility tercile, beta tercile, funding sign,
and temporal fold. It also computes rank-spread forward returns at 6 and 24 bars
against an equal-weight benchmark.

Terciles use one predeclared boundary across the union of coins in both
datasets; they are not fitted per dataset. The observer is passive and a
synthetic-data check confirmed identical replay equity, fees, funding, price
PnL, turnover, drawdown, and coin contributions with and without observation.

To reproduce after restoring or recollecting both archived datasets:

```bash
python backtest/run_momentum_failure_attribution.py \
  --original-fixture data/clean_room/hyperliquid_4h_current.json \
  --original-funding data/clean_room/hyperliquid_4h_funding.json \
  --unseen-fixture <path-to-unseen-fixture> \
  --unseen-funding <path-to-unseen-funding-manifest> \
  --output data/research_artifacts/cross_sectional_momentum_failure_attribution_replay.json
```

## Original-side evidence

This is verification of the available half only, not the requested cross-dataset
attribution. Fixed-unit segment results:

| Segment | Net PnL | Price PnL | Funding | Fees |
|---|---:|---:|---:|---:|
| Fold 1 | +7.91% | 98.09 | -6.38 | 12.63 |
| Fold 2 | +13.21% | 143.98 | +1.52 | 13.40 |
| Fold 3 | -9.76% | -76.18 | -8.47 | 12.94 |
| Fold 4 | +23.64% | 255.17 | -5.21 | 13.61 |
| Fold 5 | +10.04% | 116.90 | -4.74 | 11.78 |
| Locked holdout | +16.51% | 179.21 | -1.49 | 12.58 |

Price PnL dominates funding in every segment. Funding is negative in four of six
segments but is not large enough to explain the fold-level sign reversal. The
locked-holdout result reproduces the report's positive original-side outcome.
Top-three positive/negative concentration is high across folds, reinforcing the
existing coin-concentration concern.

The findings summarized above are the retained repository record for the
completed cross-dataset replay.

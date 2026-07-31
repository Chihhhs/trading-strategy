# Route30 preleader prediction study

Date: 2026-07-29

## Hypothesis

Some observable changes should occur before a rank-6+ candidate becomes a
future Relative Strength top-5 or top-1 coin. This study tests each feature
independently; it does not fit a model or create a composite score.

## Event and target

Input events are the 7,038 `preleader_candidate` rows from
`route30_capital_formation_study.json`. Each candidate is rank greater than
five and is not the current Route30 target. The ledger adds:

- future top-5 and top-1 status at 1/3/6 bars;
- first bar to reach top-5/top-1 within six bars;
- future 1/3/6-bar residual return;
- MFE and MAE through each horizon;
- whether the candidate became a Route30 entry within six bars;
- Initial Failure only when that later Route30 entry is observed.

The feature buckets are fixed before inspection: OI change/z-score, volume
ratio, funding percentile, 3/6/12-bar momentum, BTC regime, market breadth,
sector breadth, volatility, and current rank.

## Results

Artifact: `data/research_artifacts/route30_preleader_prediction_study.json`.

- 7,038 preleader candidates.
- 125 became a Route30 entry within six bars.
- 15 of those later entries were labelled Initial Failure.
- All factors received `HOLD`; none qualified for a single-factor replay.
- Current rank 6-10 strongly predicts near-term top-5/top-1 arrival, but this
  is already a late Relative Strength signal and does not identify earlier
  capital formation.
- Positive 3/6-bar momentum buckets have higher top-5/top-1 rates, but their
  matched residual excess reverses between discovery and confirmation.
- BTC-positive and volume-expansion buckets show isolated positive results,
  but not a stable factor-level improvement across the required splits.
- OI change, OI z-score, and funding percentile are inconsistent across
  discovery and confirmation and remain cross-venue proxies.
- Sector breadth is unavailable because no explicit sector map was supplied.

## Factor decisions

| Factor | Decision | Reason |
| --- | --- | --- |
| OI change / OI z-score | HOLD | Proxy signal changes sign between splits; no stable matched increment |
| Volume ratio | HOLD | Some positive buckets, but no persistent early-leader effect |
| Funding percentile | HOLD | Cross-venue and inconsistent; insufficient causal evidence |
| Momentum 3/6/12 | HOLD | Predictive when already positive, but not stable versus matched control |
| BTC regime | HOLD | Positive regime helps in some splits but does not isolate candidate formation |
| Market breadth | HOLD | Regime-dependent and not consistently incremental |
| Sector breadth | HOLD | Data unavailable |
| Volatility | HOLD | Strong top-1 rates in high volatility do not imply stable residual excess |
| Current rank | HOLD | Predictive, but too late to answer the early-capital-formation question |

There is no defensible `next_factor` for Route30 replay from this fixture.
Forcing one would select on the inspected data and violate the research
objective. The next replay should wait for a fresh fingerprinted boundary or
validated Order Flow data.

## Validation and leakage controls

- Chronological 60/20/20 discovery/confirmation/diagnostic-OOS split.
- The known fixture OOS is explicitly diagnostic, not new OOS.
- Fixed buckets are not computed from the OOS distribution.
- Features are event-time values; future rank, return, MFE, MAE, and later
  Initial Failure are labels only.
- OI/funding uses prior completed UTC-day proxy alignment.
- Six-bar per-coin event cooldown reduces overlap but does not make events
  independent.
- Matched controls use same timestamp, same current-rank bucket, and current
  trend eligibility; they are not a perfect causal control.

## Decision

`HOLD`: no factor is ready for Route30 replay. The study successfully rejects
the idea that a simple single feature in the current proxy data has already
identified early capital formation.

## Next smallest experiment

Acquire a fresh price/derivatives boundary or clean Hyperliquid trade/L2 tape,
then repeat the same fixed event ledger. Do not add filters or change Route30
until one factor improves both leader-arrival probability and matched residual
return in confirmation and a genuinely new OOS period.

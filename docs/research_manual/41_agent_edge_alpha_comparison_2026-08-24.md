# Agent workflow edge/alpha comparison

Date: 2026-08-24
Scope: research evidence transfer and comparison only. No strategy wiring, no parameter tuning, no paper/live state change, and no execution authorization.
Source: `/root/agent-trading-workflow`, `/root/research-quant`, snapshot date 2026-08-23/24.
Safety boundary: all imported material remains research-only; `execution_authorized=false`.

## Imported snapshots

Copies are retained under
[`external/agent_trading_workflow_2026-08-24/`](external/agent_trading_workflow_2026-08-24/)
with source names and dates preserved:

- Edge report from `/root/research-quant/EDGE_REPORT.md`.
- Factor report from `/root/research-quant/FACTOR_REPORT.md`.
- Paper policy snapshot from `agent-trading-workflow/docs/current-paper-policy.md`.
- Validation framework from `agent-trading-workflow/docs/paper-validation-framework.md`.
- Alpha-discovery goal-state snapshot.
- Latest expectancy report, status `HOLD` with zero attributed closed trades.

## Agent-side claim

The workflow's current Feature Packet v3 exposes two sealed deterministic edge
signals:

1. `atr_expansion_ratio_48h`: ATR(48) divided by its rolling 192-bar mean;
   above 1.2 is expansion and below 0.8 is contraction.
2. `vol_regime_percentile_72h`: 72-bar volatility ranked against a long
   historical window; above 0.7 is high and below 0.4 is low.

Its edge report claims a volatility-regime long effect across 20 assets with
mean full-period Sharpe +0.855, 20/20 positive Sharpe, and p < 0.0001. The
ATR-expansion variant reports mean Sharpe +0.617, also 20/20 positive. These are
full-period results, not unseen-universe holdout validation.

A separate on-chain netflow proxy is exposed in the packet but marked
research-only. It is a close-position volume imbalance proxy, not wallet-flow
evidence, and cannot be used directionally until independent timestamp-matched
walk-forward validation passes.

## Comparison with local momentum result

| Item | Local 4h momentum | Agent edge/alpha |
|---|---|---|
| Contract | Frozen 84-bar lookback, 6-bar rebalance, long-3/short-3 | Full-period factor/event studies plus LLM paper observation |
| Universe test | Original ten coins then disjoint unseen ten coins | Historical top-20 factor study; current Top-30 paper packet |
| Holdout | Original locked holdout +16.51%, unseen -29.50% | No equivalent locked unseen holdout yet |
| Stability | Unseen folds range -19.68% to +31.51% | Full-period cross-sectional consistency only |
| Main failure mode | Universe transport, coin concentration, temporal instability | Missing OOS gate and insufficient forward sample |
| Current decision | Reject portability; do not tune or wire | Paper observation only |

Both approaches agree that high-volatility exposure materially changes outcomes.
They interpret it differently. The agent edge treats volatility expansion as a
long risk-premium context. The momentum attribution shows its high-volatility
bucket lost about -227.85 units across unseen segments while low-volatility
gained about +138.36 units. This does not disprove the agent factor because the
contracts differ, but it rejects the assumption that high-volatility exposure is
automatically beneficial across universes and portfolio constructions.

Coin concentration is another shared warning. The momentum replay has large
opposing coin contributions such as ZRO -242.41 versus CRV +288.57 in unseen
segments. The agent expectancy gate also requires at least three symbols and
three months with maximum 50% concentration before promotion.

## Transfer decision

Do not import either signal into this repository's paper/live strategy surface.

- The rejected 4h momentum hypothesis stays rejected after the unseen holdout.
- Vol-regime/ATR signals may remain context-only evidence in the agent workflow.
- They require a new pre-registered protocol: disjoint universe, common history,
  locked holdout, post-cost accounting, concentration limits, and temporal-fold
  stability before being considered alpha.
- The netflow proxy additionally needs at least 20 assets of timestamp-matched
  walk-forward validation and must not count as directional evidence today.

The useful transfer is methodological: preserve immutable source snapshots,
distinguish risk-premium context from validated alpha, and require an unseen
locked holdout before any promotion discussion.

## Same-day edge OOS test

A diagnostic-only replay tested the three agent-side signals over the latest
one-year window ending 2026-08-22 using the same 20 assets and 9 bps per-side
cost assumption as the original report. MATIC was retained despite its older,
non-overlapping window because the original study included it; it does not
change the conclusion.

The original `vol_regime` implementation is already causal. The original
`atr_expansion` and combined variants were retested with an explicit one-bar
signal shift to avoid lookahead. Results:

| Signal | Mean OOS Sharpe | Positive | Mean return |
|---|---:|---:|---:|
| Vol regime long | -0.710 | 2/20 | -41.57% |
| ATR expansion, causal | -0.228 | 7/20 | -11.33% |
| Combined, causal | -0.066 | 8/20 | -5.04% |

Vol-regime remains significantly negative even at zero cost: mean Sharpe
-0.621 with only 4/20 positive. Its failure is therefore not a transaction-cost
artifact. During the active windows, the average underlying market return was
-71.73%, so much of the long-only result reflects adverse market conditions;
however, vol-regime's raw active return averaged -96.58% annualized and was
positive on only 4/20 assets, so it underperformed rather than merely tracking
a falling market.

ATR expansion improves after causal correction but is statistically
indistinguishable from zero (`p=0.18`). Combined is also not significant
(`p=0.67`). Neither passes an OOS gate.

**Verdict:** the prior full-period 20/20 result does not survive the latest
one-year OOS window. Keep all three signals as context-only research evidence.
Do not use them as directional alpha or promotion evidence in either repository.

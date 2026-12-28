# Liquidation Mean-Reversion Event Study v1

## Hypothesis

When a coin's 5-minute long or short liquidation notional exceeds the strict
99th percentile of its preceding 30 calendar days, the forced order flow
temporarily overshoots price and is followed by mean reversion over 5m, 15m,
30m, or 1h.

Long liquidations are treated as a sell shock, so positive forward returns
support reversion. Short liquidations are treated as a buy shock, so negative
forward returns support reversion. This is an event study, not a trading rule.

## Event and target

Input rows are UTC 5-minute bar-close observations with `coin`, `timestamp`,
`close`, `liquidation_long_usd`, and `liquidation_short_usd`. The detector uses
only rows strictly before the event timestamp. It requires a full 30-day
history (8,640 five-minute bars), applies the 99th percentile separately to
long and short notional, and retains the larger side when both qualify.

Forward returns use the event close and exact 5m/15m/30m/1h future closes.
Events within 60 minutes are collapsed to the first qualifying event. The
ledger retains raw and shock-signed reversion returns in basis points.

## Data contract

The runner accepts JSON (`[{...}]`, `{"rows": [...]}`, or `{coin: [...]}`),
JSONL, and CSV. Timestamps may be Unix seconds/milliseconds or ISO-8601.
The provider must document venue, liquidation definition, timezone, coverage,
gaps, aggregation, and whether notional is mark-price or execution-price
based. Missing rows are not silently backfilled.

## Validation plan

Run the predeclared threshold first, then report results by liquidation side,
coin, and calendar year. Compare event returns with timestamp/coin-matched
non-event bars, test 95th/99th/99.5th percentile sensitivity, and use a fresh
time-ordered OOS year. Require adequate event counts and bootstrap or clustered
confidence intervals before any follow-up. Check that direction is consistent
across coins and years rather than being concentrated in one market episode.

Example:

```powershell
python backtest/liquidation_event_study.py --input data/research/liquidations_5m.json --output data/research/liquidation_mean_reversion_v1
```

## Results

Not run: the repository currently has no qualifying historical liquidation
dataset. Existing derivatives fixtures contain funding, open interest, and
basis, which are not liquidation observations.

## Threats to validity

- Vendor liquidation feeds may omit venues, aggregate both sides, or revise records.
- A 99th-percentile threshold is still sensitive to regime changes and data gaps.
- Five-minute close returns can hide intrabar path and execution costs.
- Overlapping market-wide liquidation events create dependence across coins.
- Liquidations can be a continuation signal during cascading deleveraging; the
  sign is an empirical question, not an assumption for promotion.

## Decision: HOLD

The mechanism is falsifiable, but there is no in-repository input data and no
result. This does not authorize paper or live execution.

## Next smallest experiment

Acquire one venue's complete UTC 5m liquidation history plus matching 5m OHLCV
for at least two calendar years and five liquid coins. Run the frozen detector,
then add matched baselines and clustered uncertainty without changing the event
definition.

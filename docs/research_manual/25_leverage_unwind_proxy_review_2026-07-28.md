# Leverage Unwind Proxy Review — 2026-07-28

## Question

Which OI + volume + price events represent short-term liquidity imbalance and
provide a statistically significant 15m–1h trading advantage?

## Evidence reviewed

The existing 15m price fixture and daily OI fixture produced 15 proxy events:
12 `long_unwind` and 3 `short_unwind`, across BTC, ETH, and BNB in 2026.
There is no liquidation feed, bid/ask, spread, depth, or intrabar execution
data in this study.

## Result

| Direction | N | 15m mean | 30m mean | 1h mean | 1h sign test | 1h mean after 13 bps |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| long unwind | 12 | +37.5 bps | +35.5 bps | +70.9 bps | nominal p=0.0063 | +57.9 bps |
| short unwind | 3 | -15.0 bps | -35.3 bps | -41.3 bps | p=0.25 | -54.3 bps |

The long 1h result remains positive after removing the largest observation
(about +58.6 bps mean), but it is not independent evidence: BNB supplies 7 of
12 long events and all 7 are positive at 1h; ETH supplies 4 and BTC only 1.
The event definition also reuses one daily OI shock across many intraday bars.

## Interpretation

The only candidate worth retaining is:

> negative 15m price shock + extreme daily OI decline + extreme 15m volume,
> interpreted as a possible long-position unwind.

There is no support for a symmetric short-unwind reversal. The observed long
effect may instead be ordinary dip recovery, a BNB-specific regime, a daily-OI
alignment artifact, or selection from a small sample. The nominal sign-test
value is not a valid promotion p-value under cross-event and cross-coin
dependence.

## Decision: HOLD

Not statistically established as a tradable advantage. Do not wire it into
paper/live execution.

## Frozen result classification

For the unchanged event definition, classify the 1h path using only the event
bar close, the preceding 15m close, and the exact 1h close:

- `Full Recovery`: 1h close is at or above the preceding 15m close.
- `Partial Recovery`: 1h close is above the event close but below the preceding
  15m close.
- `Continued Decline`: 1h close is at or below the event close.

Baseline classification is 4 Full, 7 Partial, and 1 Continued Decline out of
12 events. The frozen questions for an untouched future interval are 1h
positive-return rate, Full/Partial/Continued proportions, and whether recovery
within 60 minutes appears in more than one coin.

## Next smallest falsification

Rebuild the event detector with one event per coin per OI-change day, add
coin-clustered or day-clustered uncertainty, use a fresh time-ordered OOS
period, and require a matched non-event baseline with fees, spread, and
slippage. Prefer 5m OI and liquidation data if the question is specifically
about forced liquidation and liquidity imbalance.

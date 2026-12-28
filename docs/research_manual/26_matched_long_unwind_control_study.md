# Matched Long Unwind Control Study v1

This is research-only. It does not create a strategy, change an event rule, or
authorize paper/live execution.

## Frozen comparison

Long Unwind events retain the existing price-drop + volume-spike + OI-drop
definition. Controls are same-coin large-down/high-volume observations with no
OI drop, matched one-to-one using fixed, predeclared calipers: event-return
relative difference <=25% and absolute difference <=50 bps, volume percentile
difference <=0.5 percentage point, pre-event 4h trend difference <=100 bps.
Controls must be on a different calendar date and are not reused.

Both sides apply Coin+Date representative selection followed by an earliest
event per Coin within a 24h cooldown. Bootstrap resamples matched-pair
differences 20,000 times and reports the mean difference, 95% interval, and
probability that Long Unwind exceeds control.

## Targets

Compare 15m, 30m, 1h, and 4h forward returns, 4h recovery to pre-event price,
maximum favorable excursion, and maximum adverse excursion. Results remain
descriptive; a positive difference is not a trading-edge claim.

## Current run

Using the same 15m window across BTC, ETH, BNB, SOL, XRP, DOGE, ADA, and LINK,
the frozen calipers produced 13 matched pairs. The paired bootstrap results
were:

| Metric | Mean Long Unwind - Control | 95% interval | P(mean difference > 0) |
| --- | ---: | ---: | ---: |
| 15m return | +8.5 bps | [-28.3, +45.7] | 67.7% |
| 30m return | +12.6 bps | [-21.4, +51.6] | 74.2% |
| 1h return | +61.6 bps | [+9.6, +124.4] | 99.3% |
| 4h return | -0.9 bps | [-66.5, +62.7] | 49.7% |
| MFE | +73.8 bps | [+4.7, +151.2] | 98.3% |
| MAE | -47.5 bps | [-114.9, +11.2] | 6.4% |
| 4h recovery rate | +46.2 pp | [+23.1, +69.2] | 100.0% |

Long Unwind recovered to the pre-event price in 8/13 pairs (61.5%), versus
2/13 controls (15.4%). The 1h return and recovery results are positive, but
the 4h return is indistinguishable from zero and the negative MAE difference
means the Long Unwind path can be more adverse before recovery. Pair counts by
coin are BTC 1, ETH 2, BNB 3, SOL 2, XRP 2, DOGE 1, ADA 1, and LINK 1;
per-coin confidence is therefore inadequate.

Decision remains `HOLD`: this does not establish liquidation causality or a
tradable edge.

## First independent OOS collection

The first untouched collection covers `2026-07-10T12:45:00Z` through
`2026-07-27T19:01:42Z`, with 30 days of warm-up. All eight requested coins have
4,538 Binance 15m price bars and 47 Bybit daily OI observations including the
warm-up. The frozen OOS run found 1 Long Unwind candidate and 18 controls, but
0 matched pairs. The OOS metrics are therefore unavailable and the gate cannot
pass. Matching rules were not relaxed.

## Frozen independent OOS gate

The next evaluation must use a completely new time interval that did not
participate in event discovery, matching, or interpretation. Keep all of the
following unchanged:

- Event Definition
- thresholds
- Coin+Date deduplication
- 24h cooldown
- matched-control calipers

Only report:

- 1h return difference
- 4h recovery-rate difference
- event count
- per-coin direction

Upgrade the result to `possible_real_short_term_phenomenon` only if the new
interval has positive 1h difference, positive direction in a majority of coins,
and no single coin or event dominates. Otherwise retain `HOLD` and classify the
earlier result as sample- or data-structure-sensitive. This gate does not
authorize a strategy or trading execution.

# Two-track research revalidation — 2026-07-31

## Scope and safety

This report narrows new research to `cross_sectional_momentum 4h` and
`order_absorption_v1`. It does not change Route30, paper, live, runtime
configuration, or execution authorization. `execution_authorized=false`.

No Fib, trendline, S/R zone, EMA confirmation, or additional indicator filter
was introduced. The work is falsification-first and research-only.

## 1. Cross-sectional momentum 4h

### Frozen contract

- Hyperliquid perpetual 4h bars; the existing ten-coin manifest universe.
- 84-bar lookback, 6-bar rebalance, three strongest longs and three weakest
  shorts, seven overlapping cohorts spaced six bars apart, 00:00 UTC anchor.
- Existing equal-weight/market-neutral sizing and 1,000 USDC replay capital.
- Fee 4.5 bps and slippage 2.0 bps per side; exact historical funding retained.
- Chronological development folds, locked 720-bar holdout, and rolling anchor
  scenarios; no parameter or filter search.

### Results

The exchange-constrained replay returned **+16.32% net**, **7.43% maximum
drawdown**, **651 submitted leg adjustments**, **415 below-minimum-notional
skips**, and **18.5161x turnover**. The fixed-unit locked holdout was +16.10%
net with 7.47% drawdown. The 5 chronological development windows were
`+8.08%, +5.12%, +5.75%, +17.47%, -8.50%`; 4/5 were positive. The 30 rolling
anchor scenarios were 24/30 positive; stressed scenarios were also 24/30
positive.

Portfolio expectancy is reported as the net return distribution over the five
predeclared windows, not as a fabricated per-order statistic. The exchange
replay implementation does not retain an independent closed-trade ledger.

Coin contribution in the exchange replay was: `kBONK +86.34`, `UNI +35.01`,
`ETH +32.59`, `AAVE +29.63`, `NEAR +20.87`, `BTC +16.31`, `ONDO +12.59`,
`XRP -7.18`, `SOL -25.25`, `SUI -25.67` percentage-point contribution to
portfolio PnL. `kBONK` was 37.00% of positive contribution. Time-window
concentration is visible in the +17.47% best window and -8.50% worst window;
the positive result is not uniform across windows.

### Unseen-universe gate and decision

**Decision: insufficient evidence.** The available 4h fixture contains only
the selected ten coins. The only alternate 4h fixture available for a
potential unseen-universe check contains four coins, which cannot support the
same long-3/short-3 contract and has no matched ten-coin funding/universe
contract. Therefore the unseen-universe requirement is blocked, not passed by
proxy. The result remains isolated research evidence; no paper or live
promotion follows.

## 2. Order absorption v1

### Frozen event contract

One event only: in a non-overlapping 60-second coin window, validated
aggressor-side notional is at or above the coin's prior-24-hour 90th percentile
and the mid-price response is low or opposite: absolute 60-second mid return
is at most 25% of the prior-24-hour median absolute 60-second return, with the
signed return opposing the signed aggressor flow when non-zero. A second event
cannot start until the prior event's 30-minute outcome window ends. No L2
replenishment condition is used in v1; it is optional only after clean paired
book snapshots exist.

Targets are mid-price forward returns at 5m, 15m, and 30m. Controls are
timestamp-matched non-event 60-second windows from the same coin, with the
same overlap exclusion. Fee-adjusted outcomes subtract 4.5 bps fee plus 2.0
bps slippage per side for a round-trip diagnostic; raw mid returns remain
separately reported.

### Results and blockers

The raw QA replay passed structural checks but found only **40 trades**, **4
L2 snapshots**, **0 event rows**, and a bounded REST polling sample rather than
a complete historical tape. Aggressor-side mapping is not validated by the
current contract, there are no continuous mid-price observations for 5/15/30m
attachment, and matched controls cannot be formed. Consequently event count,
forward returns, fee-adjusted outcomes, and concentration are all **not
estimable**. The raw-data status remains `PASS_RAW_UNDERPOWERED` / `NEXT`; it
is not alpha evidence.

## Explicit blockers

1. Momentum: no valid unseen ten-coin (or larger) 4h universe with matched
   funding and the frozen contract.
2. Absorption: incomplete polling tape, unvalidated side mapping, only four
   book snapshots, zero valid events, and no forward outcome rows.
3. Neither track has a complete promotion gate. Paper/live wiring and exchange
   orders remain out of scope.

## Exact next experiment

1. Freeze and obtain a point-in-time 4h Hyperliquid dataset with at least ten
   coins not used in the selected manifest, common history, and matched funding
   coverage. Run the unchanged momentum contract once; report the same metrics
   and require a positive, non-concentrated unseen-universe result.
2. Capture a continuous UTC trade plus L2 tape for BTC, ETH, SOL, and BNB long
   enough to provide at least 24 hours of prior baseline and 30 minutes after
   each candidate event. Validate side mapping against quote-side behavior,
   then run the frozen 60-second event detector exactly once with matched
   controls and 5/15/30m outcomes. Do not tune thresholds from those outcomes.

Until both complete gates pass, no strategy promotion is allowed.

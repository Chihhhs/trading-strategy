# Route30 Timing Study

- Date: 2026-07-30
- Status: `HOLD` / design and data-contract phase
- Scope: research-only; no Route30, filter, model, parameter search, paper/live,
  or `execution_authorized` change

## 1. Research question

The question is not whether a feature predicts the next Route30 entry. It is:

> Before Relative Strength becomes visible, does a repeatable, observable flow
> event occur early enough to distinguish a future leader from a matched control?

The causal ordering to test is:

```text
information or allocation
  -> trades / order flow
  -> liquidity and depth change
  -> venue open interest / liquidation state
  -> price
  -> Relative Strength rank
  -> Route30 entry
```

The study records timestamps and ordering first. It does not turn any observed
ordering into a Route30 rule.

## 2. Largest defect in the current design

The current Route30 studies begin with a population already conditioned on a
price-derived state: `12-bar rank > 5`, valid completed-bar history, and a
per-coin cooldown. This is useful for auditing Route30, but it removes much of
the ordinary-asset state in which capital formation might begin.

The current event window also starts only 12 four-hour bars before a selected
future leader. In the design audit, rank, volume, OI, and funding anomalies often
appeared at the `-12` boundary. That is boundary censoring, not evidence that
those variables led the move. A future-selected leader window can also make the
positive event look causally cleaner than it was at the decision timestamp.

The derivatives inputs are cross-venue aggregate proxies: Bybit OI and Binance
funding/basis are not Hyperliquid venue flow. The existing Hyperliquid capture is
not a historical tape: it is bounded REST polling. The clean segment contains
1,244 trades, 356 mid snapshots, 12 events, and no complete 15-minute outcome
set. It is therefore a data-readiness diagnostic, not evidence for or against an
early leader signal.

The study must therefore separate three failures:

1. late candidate or target definition;
2. proxy timestamp/venue mismatch;
3. genuinely absent or unobservable capital formation.

## 3. Observation point and labels

### Ordinary-asset observation point

At every completed 4-hour decision close `t`, include a coin only when:

- it belongs to the fixed 38-coin research universe;
- it is not the current Route30 target at `t`;
- its current 12-bar Relative Strength rank is in the ordinary band 11–30;
- all required historical fields through `t` are present.

This is an observation universe, not a new trading filter. The band is fixed in
the design document before inspecting microstructure outcomes. The ledger keeps
all eligible rows and does not select only the rows with a later successful
leader outcome.

### Positive event

For an eligible observation at `t`, a positive event is one where the coin first
enters cross-sectional top-5 within the next six completed 4-hour bars. A
secondary label records first top-1 entry over the same horizon. The event keeps:

- `candidate_time = t`;
- `first_top5_time` and `first_top1_time`, if present;
- `first_rank_improvement_time`, defined as the first one-bar rank decrease
  after `t` and before the first top-5 time;
- the causal Route30 target-change time, if it occurs later;
- incomplete horizons explicitly marked, never silently discarded.

The positive label is future-only. No trade, depth, OI, funding, or liquidation
record after `t` may define whether the observation is eligible.

### Matched control

For each positive observation, select at least one control at the same or nearest
eligible 4-hour timestamp, excluding the positive coin. Controls must be matched
before reading their future outcomes on:

- BTC regime bucket;
- date/session block;
- current rank bucket;
- 3/6/12-bar momentum bucket;
- volatility bucket;
- sector, if a point-in-time sector map exists.

If multiple controls remain, choose the nearest fixed-distance match and retain
the eligible alternatives for sensitivity reporting. A control must not become a
future top-5 leader in the same horizon. Matching is a comparison contract, not
a prediction model.

## 4. Minimum data contract

All records use UTC exchange timestamps plus local capture timestamps, venue,
instrument, source, and sequence/ID where available. The manifest must include
coverage, gaps, duplicate rate, timestamp lag, timezone, and transformations.

| Data | Minimum fields | Observable behaviour | What it cannot prove |
| --- | --- | --- | --- |
| Raw trades | exchange time, trade ID, price, size, raw exchange side, coin, venue | transaction arrival, trade intensity, one-sided exchange-side sequence | aggressor identity until side mapping is validated |
| Best bid/ask | exchange time, bid/ask price and size | spread, mid, quote withdrawal, immediate liquidity | hidden liquidity or full queue position |
| L2 depth | snapshot/delta time, sequence, multiple levels, bid/ask sizes | depth depletion, replenishment, imbalance, liquidity migration | trader identity and unobserved venues |
| Venue OI | venue, coin, timestamp, value and unit | aggregate leverage/open-position change | long versus short identity or new versus transferred risk |
| Funding | venue, coin, interval, published time, value | leverage crowding and holding-cost state | the direction of the next trade |
| Liquidations | venue, timestamp, coin, side if published, size, price | forced-flow episode and possible squeeze | liquidations not published by the venue |
| Mark/index/mid | exchange time and price source | price alignment and impact reference | causal information arrival |
| Cross-venue flow | venue, timestamp, trades/OI/depth | migration between venues and venue leadership | complete global market flow unless coverage is broad |
| Sector map | point-in-time coin-to-sector mapping and version | sector synchronisation and rotation context | sector capital identity |

Trades, L2, venue OI, and liquidations are minimum for the capital-formation
question. Funding and sector are context. Cross-venue data is required if the
claim is “capital migrated into Hyperliquid” rather than merely “Hyperliquid
price moved.”

The existing bounded REST records remain separate diagnostic evidence. They must
not be backfilled into a historical tape or mixed with the 4-hour Route30
fixture as if they shared sampling and coverage.

## 5. Event geometry

For every positive and matched control, build a raw event timeline around the
first Relative Strength improvement, not around Route30 entry:

```text
T-120m  T-90m  T-60m  T-30m  T-15m  T0 rank-improvement  T+15m  T+30m  T+60m
   |       |      |      |      |              |              |      |      |
 trades / raw-side sequence and trade intensity ------------------------------
 bid-ask spread and L2 depth snapshots ----------------------------------------
 venue OI / funding publication / liquidation prints -------------------------
 mid-price and residual price return ------------------------------------------
 4h Relative Strength rank ----------------------------------------------------
 Route30 target change, if later ----------------------------------------------
```

Each event ledger stores the first observed timestamp for each raw transition:

- first valid trade-flow record;
- first sustained raw-side change, without calling it aggressive flow until QA;
- first depth depletion or replenishment episode;
- first venue OI change;
- first liquidation print;
- first funding publication that changes the available state;
- first mid/residual price change;
- first rank improvement;
- Route30 entry.

“First abnormal” is not tuned from the full sample. The initial pass is an
ordered raw timeline. If a deterministic abnormal boundary is required after QA,
freeze it using discovery data only, document it before confirmation, and never
select it on OOS.

The primary timing output is a distribution of lead times relative to
`T0 rank-improvement`, not an average indicator value:

```text
lead_minutes = T0_rank_improvement - T_first_observed_transition
```

Report median, interquartile range, 10th percentile, missingness, and the share
with at least 30 and 60 minutes of lead. A record occurring at the first capture
boundary is left-censored and cannot count as proven precedence.

## 6. Research steps and purpose

1. **Freeze the observation ledger.**
   Build all ordinary-asset rows, future top-5/top-1 labels, rank-improvement
   timestamps, Route30 timestamps, and completeness flags. Purpose: prove that
   the study is not selecting only successful leaders.

2. **QA the raw microstructure tape.**
   Check exchange/capture lag, duplicates, sequence gaps, trade IDs, price/size
   validity, bid/ask ordering, L2 continuity, OI publication timing, and missing
   liquidation records. Purpose: prevent timestamp order from being a collector
   artifact.

3. **Build event timelines before aggregation.**
   Store raw records and first transition timestamps for positives and controls.
   Purpose: identify whether any observation actually precedes rank improvement.

4. **Create timestamp-matched controls.**
   Match only on pre-event information and record unmatched rows. Purpose: remove
   BTC, date, volatility, rank, momentum, and sector-wide explanations.

5. **Run temporal precedence checks.**
   Compare lead-time distributions, left-censoring, positive/control timing
   differences, coin concentration, and regime concentration. Purpose: separate
   early observation from post-hoc confirmation.

6. **Run falsification.**
   Use discovery/confirmation/new OOS chronology, shuffled event timestamps, and
   placebo windows. Do not optimize thresholds or fit a classifier. Purpose:
   test whether the ordering survives controls and time boundaries.

7. **Only then assess tradeability.**
   Check whether the lower tail of lead time is still at least 30–60 minutes and
   apply spread, latency, slippage, and fee assumptions. Purpose: distinguish an
   observable ordering from an executable lead.

## 7. Three possible outcomes

### Outcome A — Observable early flow

Trade/depth/OI/liquidation transitions consistently precede rank improvement by
30–60 minutes, separate positive events from controls, and survive coin/regime
and time splits. This supports a narrowly defined follow-up event replay. It does
not authorize a Route30 filter or live execution.

### Outcome B — Proxies are confirmation only

Price or rank improves first, while OI, funding, volume, or aggregate depth
changes appear afterward or at the capture boundary. The conclusion is not that
capital formation does not exist; it is that these available proxies cannot
observe it early enough. Stop using them as early-signal evidence.

### Outcome C — No identifiable difference

Positive and matched-control timelines have overlapping lead distributions,
results change sign across splits, or effects concentrate in a few coins or one
regime. Record:

> Existing data is insufficient to support the Early Leader Hypothesis.

The next step is better point-in-time coverage and venue observability, not more
technical indicators or combinations.

## 8. Decision and stop conditions

Current decision: `HOLD` for data and design, not `KEEP-RESEARCH` for a signal.

The study can only be considered evidence of an early signal if all are true:

- the transition is observed before Relative Strength;
- positive/control timing differs in the same direction;
- at least 30–60 minutes of lead remains after timestamp/latency checks;
- no small set of coins explains the result;
- no single BTC or sector regime explains the result;
- the direction survives discovery, confirmation, and a fresh OOS boundary.

Stop the early-leader hypothesis on this data contract if any required raw
microstructure field remains structurally missing, or if a complete capture
shows no stable positive/control timing difference. Do not compensate with a new
indicator, model, threshold search, or Route30 filter.

## 9. Single next experiment

Acquire one complete, point-in-time Hyperliquid trades + L2 capture for the fixed
38-coin universe, with synchronized venue OI and liquidation records where
available, then run only steps 1–5 above. Preserve raw records, keep the current
bounded REST capture as diagnostic evidence, and do not calculate a strategy
replay until the timeline QA passes.

This is the smallest experiment that can distinguish “no early signal” from
“current aggregate data cannot see the signal.”

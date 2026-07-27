# Persistent Order Execution v1

- Status: `NEXT`; research-only raw capture.
- Research mode: `new_alpha_research`.
- This is an independent dataset and ledger. It does not reuse
  `order_absorption_v1`, legacy routes, paper ledgers, or live state.

## Hypothesis

After a fixed time bucket shows unusually persistent one-sided trade flow,
the next fixed horizon has a higher probability of continuation than a
timestamp-matched baseline because a parent order is still being executed.
This tests an observable flow pattern, not the identity of a trader.

## Fixed event contract

- Bucket: UTC 1-minute buckets, with a minimum trade count and volume frozen
  before outcome calculation.
- Signal: consecutive buckets with the same raw exchange-side classification;
  no CVD or aggressor label is accepted until the side mapping is separately
  validated against the exchange data contract.
- Target: forward mid-price return, MFE, and MAE at 1m, 5m, and 15m.
- Overlap: one event per coin per bucket; overlapping horizons are reported
  separately and not treated as independent observations.
- Cost model: spread, latency, slippage, and fees are applied only after the
  event study passes raw-data and time-split checks.

## Data contract

The collector writes to `data/research/persistent_order_execution_v1/`:

- `trades.jsonl`: deduplicated raw public `recentTrades` records.
- `collector_log.jsonl`: per-coin status, counts, errors, and
  `orders_enabled=false`.
- `flow_buckets.jsonl`: deterministic UTC 1-minute buckets using the frozen
  B=+1/A=-1 transform.
- `event_ledger.jsonl`: deterministic event/outcome rows; incomplete horizons
  remain explicitly incomplete.
- `manifest.json`, `qa_report.json`, and `research_log.jsonl`: contract and
  review records.

## Event replay command

```powershell
python backtest/persistent_order_execution_event_study.py --input-dir data/research/persistent_order_execution_v1
```

The first event-study run is a plumbing and falsification run. It requires at
least 30 complete events before reporting `KEEP-RESEARCH`; fewer complete
events produce `HOLD`.

## Current run: 2026-07-26

The capture produced 2,926 deduplicated trades, 444 valid mid snapshots, 160
flow buckets, and 33 qualifying events across BNB, BTC, ETH, and SOL. Per-horizon
outcomes were available for 11 events at 1m, 12 at 5m, and 16 at 15m. Gross
signed returns were `+0.68`, `-2.93`, and `-10.51` bps; after the fixed 13 bps
cost they were `-12.32`, `-15.93`, and `-23.51` bps. These are not OOS results:
the side mapping is still an explicit transform assumption, the REST sample is
not a complete historical tape, and an earlier implementation bug left 336
collector error rows in the append-only log. The event-study decision is
`HOLD`, not `DROP`; separate the failed capture segment and obtain clean
historical or forward data before interpreting the effect.

## Failure diagnosis and clean segment

The failed rows were caused by a collector implementation error: an undefined
`raw_pass` reference was executed inside the L2 mid-price normalizer. Trade
requests continued to succeed, but L2 requests logged `l2_status=error`, so
those rows could not supply forward mid-price targets. The normalizer is fixed,
and the failed segment remains immutable evidence.

The derived clean segment is under
`data/research/persistent_order_execution_v1_clean/`: 1,244 trades, 356 mid
snapshots, 356 successful collector records, and zero collector errors. Its raw
QA is `PASS_RAW_WITH_EVENTS / NEXT`; its event replay has 12 events, 10 usable
1m outcomes, 6 usable 5m outcomes, and no 15m outcomes. The study remains
`HOLD` because the sample is forward-only and underpowered.

## Failure diagnosis and clean segment

The failed rows were caused by a collector implementation error: an undefined
`raw_pass` reference was executed inside the L2 mid-price normalizer. Trade
requests continued to succeed, but L2 requests logged `l2_status=error`, so
those rows could not supply forward mid-price targets. The normalizer is fixed,
and the failed segment remains immutable evidence.

The derived clean segment is under
`data/research/persistent_order_execution_v1_clean/`: 1,244 trades, 356 mid
snapshots, 356 successful collector records, and zero collector errors. Its raw
QA is `PASS_RAW_WITH_EVENTS / NEXT`; its event replay has 12 events, 10 usable
1m outcomes, 6 usable 5m outcomes, and no 15m outcomes. The study remains
`HOLD` because the sample is forward-only and underpowered.

The bounded REST sample is not a complete historical tape. Historical replay
requires a point-in-time trade archive with retrieval details recorded in the
manifest.

## Success and failure criteria

- `KEEP-RESEARCH`: continuation effect survives time-ordered OOS, matched
  timestamp baseline, shuffled-event placebo, and cost-aware robustness checks.
- `DROP`: effect disappears under a frozen side mapping, OOS split, or placebo.
- `NEXT`: raw records are clean but the event ledger is underpowered or data
  coverage is incomplete.

## Next experiment

Acquire a complete point-in-time trade tape, freeze side mapping and minimum
bucket rules, then populate the flow bucket and event ledgers. No paper/live
promotion is implied by this research.

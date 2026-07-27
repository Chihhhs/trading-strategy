# Order Absorption v1

- Status: `NEXT`; research-only data collection.
- Research mode: `new_alpha_research`.
- Active baseline: this experiment owns its own raw data, event ledger, costs,
  time boundaries, and replay contract. It does not reuse legacy Trend, Route,
  paper, or live ledgers.

## Hypothesis

When exchange-reported aggressive-side volume is unusually high while quoted
price impact remains unusually low over a fixed interval, the market is showing
a suspected absorption footprint and the next fixed horizon has a higher
probability of reversal than the timestamp-matched baseline because passive
liquidity is absorbing urgent flow.

This is a hypothesis about an observable execution footprint. It does not prove
that a participant is institutional or reveal parent-order identity.

## Event and target

- Primary event: predeclared percentile of signed trade volume over a fixed
  window combined with low mid-price impact and recorded L2 depth.
- Target: forward mid-price return and adverse/favorable excursion at fixed
  1m, 5m, and 15m horizons.
- Entry price: event-time mid; any strategy simulation must separately model
  spread, slippage, latency, and fees.
- Overlap: one event per coin per event window; adjacent events are excluded
  until dependence is explicitly tested.
- Aggressor-side mapping is not yet accepted. The collector preserves the raw
  exchange side and leaves classification for a separately tested transform.

## Data contract

The collector writes to `data/research/order_absorption_v1/` only:

- `l2_snapshots.jsonl`: raw Hyperliquid `l2Book` payload plus capture metadata.
- `trades.jsonl`: deduplicated raw `recentTrades` fields without user identity
  fields or inferred aggressor identity.
- `collector_log.jsonl`: per-coin request status, counts, errors, and the
  explicit `orders_enabled=false` marker.
- `event_ledger.jsonl`: reserved for deterministic event/outcome rows; no
  event is considered valid until the side mapping and fixed horizons pass QA.
- `qa_report.json`: deterministic raw-record QA and data-readiness decision.
- `research_log.jsonl`: append-only decision record for each replay/QA run.
- `manifest.json`: source, venue, coins, sampling, timezone, and limitations.

The bounded REST collector is a forward capture tool, not a complete historical
tape. For historical replay, use a point-in-time archive containing trades and
L2 snapshots/deltas; do not substitute OHLCV or the legacy signal-conditioned
L2 observations.

The public source contract is Hyperliquid's [Info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint).
For historical L2/trade replay, use the exchange's [historical data archive](https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data)
when the required date and file format are available; record retrieval details
in the manifest before replay.

## Validation plan

1. Capture BTC, ETH, SOL, and BNB with UTC timestamps and request diagnostics.
2. Validate duplicate rate, missing intervals, exchange/capture timestamp lag,
   best bid/ask ordering, and non-negative sizes.
3. Freeze event thresholds before calculating outcomes.
4. Compare event outcomes with all-timestamp and timestamp-matched baselines.
5. Split discovery, confirmation, and a fresh time-ordered OOS boundary.
6. Report distributions, bootstrap intervals, costs, regime/coin coverage, and
   placebo or shuffled-event controls.

The replay command is:

```powershell
python backtest/replay_order_absorption_data.py --input-dir data/research/order_absorption_v1
```

`PASS_RAW_UNDERPOWERED` means the records are structurally usable but there are
not yet enough historical event/outcome rows to claim a signal.

## Promotion boundary

No collector output changes runtime config, live strategy, paper ledger,
execution authorization, TP/SL protection, or exchange orders. A positive
event study would only produce `KEEP-RESEARCH` or `NEXT`; paper and live require
separate approvals.

## Current decision

`NEXT`: establish clean raw records first. The old research routes remain
historical evidence and are not a baseline for this experiment.

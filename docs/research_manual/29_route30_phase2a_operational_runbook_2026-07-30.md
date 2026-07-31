# Route30 Phase 2A Operational Runbook

## Scope

Research-only capture for one venue and four symbols: BTC, ETH, SOL, and BNB.
The default duration is seven continuous days. The collector cannot place
orders and does not read or write Route30, paper, or live state.

## Initialize

```powershell
python backtest/route30_phase2a_capture.py --init-only --output-dir data/research/route30_phase2a
```

The initialization writes only the manifest. It does not claim data coverage.

## Capture

```powershell
python backtest/route30_phase2a_capture.py --duration-seconds 604800 --output-dir data/research/route30_phase2a
```

The collector subscribes to public `trades`, `activeAssetCtx`, and optional
`bbo` streams. It creates a websocket session ID, preserves raw payloads,
records exchange and local timestamps where available, detects duplicates and
out-of-order trades, and writes connect/disconnect/gap events append-only.

A disconnect is not interpreted as zero volume. A reconnect creates a new
session and an explicit gap record. Historical backfill, if later added, must
write a separate source/session record and retain the original gap.

## Files

- `trades.jsonl`: raw public trades
- `asset_context.jsonl`: venue OI, mark, and index context
- `bbo.jsonl`: optional top-of-book
- `collector_events.jsonl`: heartbeat, reconnect, gap, duplicate, and ordering events
- `manifest.json`: contract and safety state
- `buckets_1m.jsonl`, `buckets_5m.jsonl`, `buckets_15m.jsonl`: derived only after raw QA

## Audit gate

After seven days, run the data audit against this directory. The audit must
confirm continuous coverage, timestamp alignment, symbol mapping, side mapping,
duplicate/out-of-order handling, and raw-to-derived reproducibility. Until it
passes, keep `formal_timing_study_run=false` and do not create a timing ledger.

The audit must report symbol-level coverage, missing intervals, largest gap,
capture lag, stale OI/mark/index values, duplicate IDs, out-of-order records,
and incomplete buckets. Missing data must remain missing.

## Recovery and retention

Do not rewrite raw JSONL files during recovery. Preserve the session that
failed, record the gap, and append a new session. Derived buckets are
rebuildable products and may be regenerated into a separate derived directory;
raw evidence is append-only.

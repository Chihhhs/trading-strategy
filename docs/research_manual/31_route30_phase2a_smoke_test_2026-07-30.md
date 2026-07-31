# Route30 Phase 2A Runtime Smoke Test

Date: 2026-07-30

Decision: `A_SMOKE_PASS_7DAY_CAPTURE_ALLOWED`.

This is operational evidence only. No Timing Study, leader/control sample,
signed-flow research, strategy, Route30 change, paper/live change, or execution
authorization was performed.

## Run

- Venue: Hyperliquid WebSocket
- Symbols: BTC, ETH, SOL, BNB
- Initial smoke duration: 30 minutes
- Controlled reconnect: 1
- Restart/append-only child process: 1 additional 30-second process
- WebSocket sessions observed after restart: 3
- `formal_timing_study_run`: `false`
- `execution_authorized`: `false`

## Stream totals

- Individual trades: 27,168
- `activeAssetCtx` messages: 7,108
- `bbo` messages: 56,104
- subscription acknowledgements: 36 across the smoke and restart sessions
- malformed messages: 0
- unknown channels: 0
- raw payload hash mismatches: 0
- out-of-order trades: 0
- duplicate payload conflicts: 0

Duplicate trade IDs were observed after reconnect and were retained and
reported; they were not silently discarded from the raw smoke evidence.

## Per-symbol result

All four symbols received trades and non-null `mark_px`, `open_interest`, and
`oracle_px`. Raw trade side values were limited to `A` and `B`; no unknown side
was observed. Complete per-symbol counts, side notionals, exchange/capture
timestamps, gaps, context freshness, and value changes are in:

- `data/research/route30_phase2a/per_symbol_stream_summary.json`
- `data/research/route30_phase2a/timestamp_latency_report.json`
- `data/research/route30_phase2a/malformed_duplicate_out_of_order_report.json`

## Reconnect and restart

The controlled reconnect ended the first session, created a new session ID,
resent all subscriptions, and resumed trades/context/bbo messages. The restart
check launched a separate process against the same directory:

- old JSONL prefix preserved: `true`
- append-only size check: `true`
- child process return code: `0`
- session boundaries remain identifiable: `true`

See `data/research/route30_phase2a/restart_append_only_report.json` and
`data/research/route30_phase2a/reconnect_test_report.json`.

## Aggressor-side status

- `aggressor_side_semantics_documented=true`
- `aggressor_side_runtime_validated=true`
- `B -> positive documented buy-aggressor sign`
- `A -> negative documented sell-aggressor sign`
- formal signed-flow research: `false`

The raw side and payload remain authoritative. Runtime validation means that
real websocket payloads parsed known `A/B` values and deterministic mapping
tests passed; it does not claim a market edge or authorize signed-flow research.

## Gate interpretation

The smoke gate passed, so the collector is authorized to begin the separate
seven-day raw capture. This does not set `formal_timing_study_run=true` and does
not authorize any Route30 or trading change. The seven-day capture must still
pass the full coverage, gap, timestamp, raw-rebuild, and symbol-level audit.

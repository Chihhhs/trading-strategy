# Route30 Phase 2B Capture Health

This document records operational monitoring only. It does not run leader detection, timing analysis, factor comparison, prediction, or strategy replay.

## Current audit

The latest artifact is `data/research_artifacts/route30_phase2b_health_latest.json`.

- Classification: `DEGRADED`
- Required raw streams are still receiving events for BTC, ETH, SOL, and BNB.
- Recent heartbeat and file growth imply the collector is active; direct process PID state is unavailable to this audit and is reported as `unknown_without_pid`.
- `subscription_ack` events are not present in the current collector event log, so subscription status is only inferred from resumed stream traffic.
- No research statistics were generated.
- `formal_timing_study_run=false`
- `execution_authorized=false`

## Health semantics

`HEALTHY` requires all required streams and symbols to be fresh, storage and JSONL integrity to be clean, and subscription acknowledgement to be recorded. `DEGRADED` records short gaps, stale optional BBO, latency, or an operational state that is inferred rather than explicitly acknowledged. `FAILED` is reserved for corruption, unresolved required-stream staleness, write/storage failure, or an invalid schema/version boundary.

The checker separately reports process liveness, websocket liveness, subscription acknowledgement, stream receiving, and symbol receiving. A missing event is never interpreted as zero volume or unchanged OI.

## Capture freeze

Until the seven-day window and final raw audit complete, do not run buckets, rank alignment beyond availability metadata, leader/control sampling, transition detection, timing calculations, or strategy research. Raw JSONL remains append-only and is not deleted, compressed, or rewritten.

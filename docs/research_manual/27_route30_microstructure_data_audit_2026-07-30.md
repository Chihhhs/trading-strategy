# Route30 Phase 2 Microstructure Timing Study: Data Audit

Decision: `E_DATA_QUALITY_OR_COVERAGE_INSUFFICIENT`.

Formal timing study was not run. No Route30, paper/live, filter, model, threshold search, or execution authorization change was made.

## Required data contract

Phase 2 requires point-in-time UTC trades, validated aggressor side, trade price/quantity, venue OI, mark price, and index price. The audit also requires source/venue/symbol identity, missing interval records, timestamp alignment, and continuous 1m/5m/15m rebuildability.

## Dataset audit

### `data\research\persistent_order_execution_v1_clean`

- source: `None`; capture mode: `None`; symbols: `BNB, BTC, ETH, SOL`
- counts: `{"duplicate_trade_ids": 0, "l2_or_mid": 356, "malformed_lines": 0, "trades": 1244}`
- field coverage: `{"aggressor_side": {"exchange_side": 1244}, "index_price": {"index_price": 0}, "mark_price": {"mark_price": 0}, "trades": {"captured_at_ms": 1244, "coin": 1244, "exchange_time_ms": 1244, "price": 1244, "size": 1244, "trade_id": 1244, "venue": 1244}, "venue_open_interest": {"open_interest": 0, "venue_oi": 0}}`
- point-in-time rebuild: `{"capture_timestamp_present": true, "complete_historical_tape": null, "exchange_timestamp_present": true, "reason": "not established"}`
- raw side: `{"interpretation": "raw exchange side only; B=+1/A=-1 is an unvalidated transform", "mapping_validated": false, "present": true}`
- bucket readiness: `{"15m": false, "1m": false, "5m": false, "reason": "records are sparse polling observations and required OI/mark/index fields are absent; aggregation would create false continuity"}`

### `data\research\order_absorption_v1`

- source: `Hyperliquid public info endpoint`; capture mode: `bounded_rest_polling`; symbols: `BNB, BTC, ETH, SOL`
- counts: `{"duplicate_trade_ids": 0, "l2_or_mid": 0, "malformed_lines": 0, "trades": 40}`
- field coverage: `{"aggressor_side": {"exchange_side": 40}, "index_price": {"index_price": 0}, "mark_price": {"mark_price": 0}, "trades": {"captured_at_ms": 40, "coin": 40, "exchange_time_ms": 40, "price": 40, "size": 40, "trade_id": 40, "venue": 40}, "venue_open_interest": {"open_interest": 0, "venue_oi": 0}}`
- point-in-time rebuild: `{"capture_timestamp_present": true, "complete_historical_tape": null, "exchange_timestamp_present": true, "reason": "not established"}`
- raw side: `{"interpretation": "raw exchange side only; B=+1/A=-1 is an unvalidated transform", "mapping_validated": false, "present": true}`
- bucket readiness: `{"15m": false, "1m": false, "5m": false, "reason": "records are sparse polling observations and required OI/mark/index fields are absent; aggregation would create false continuity"}`

## Blocking conclusion

The existing records preserve raw exchange-side trades and exchange/capture timestamps, but they do not contain venue-level OI, mark price, or index price. The raw-side transform is not validated. The recentTrades REST capture is sparse polling, not a complete point-in-time tape; creating 1m/5m/15m buckets would falsely imply continuous coverage.

Therefore the formal Phase 2 leader/control timing study is stopped at data QA. The only next action is to acquire the missing synchronized point-in-time data and rerun this audit before building timelines.

# Route30 Phase 2A Coverage Audit

Decision: `E_COLLECTION_OR_SAMPLE_INSUFFICIENT`.

`formal_timing_study_run=false`; this audit does not create timing events, transitions, factors, thresholds, or strategy logic.

## Required checks

{
  "trades": false,
  "aggressor_side_mapping": false,
  "venue_oi": false,
  "mark_price": false,
  "index_price": false,
  "symbols": false,
  "raw_rebuild_inputs": false,
  "seven_day_capture": false,
  "no_malformed": true,
  "duplicates": true,
  "out_of_order": true
}

## Counts

{
  "trades": 0,
  "asset_context": 0,
  "bbo": 0,
  "collector_events": 0,
  "malformed": 0,
  "duplicate_trade_keys": 0,
  "out_of_order_trades": 0,
  "disconnect_or_gap_events": 0
}

## Symbol coverage

{
  "BNB": {
    "trade": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "asset_context": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    }
  },
  "BTC": {
    "trade": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "asset_context": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    }
  },
  "ETH": {
    "trade": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "asset_context": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    }
  },
  "SOL": {
    "trade": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "asset_context": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 0,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 0,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": null,
      "capture_end_ms": null,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    }
  }
}

## Gap report

{
  "events": [],
  "missing_is_not_zero": true
}

## Timestamp alignment

{
  "trades": {
    "records": 0,
    "exchange_timestamp_records": 0,
    "capture_timestamp_records": 0,
    "exchange_start_ms": null,
    "exchange_end_ms": null,
    "capture_start_ms": null,
    "capture_end_ms": null,
    "capture_lag_ms": {
      "count": 0,
      "median": null,
      "max": null
    }
  },
  "asset_context": {
    "records": 0,
    "exchange_timestamp_records": 0,
    "capture_timestamp_records": 0,
    "exchange_start_ms": null,
    "exchange_end_ms": null,
    "capture_start_ms": null,
    "capture_end_ms": null,
    "capture_lag_ms": {
      "count": 0,
      "median": null,
      "max": null
    }
  },
  "bbo": {
    "records": 0,
    "exchange_timestamp_records": 0,
    "capture_timestamp_records": 0,
    "exchange_start_ms": null,
    "exchange_end_ms": null,
    "capture_start_ms": null,
    "capture_end_ms": null,
    "capture_lag_ms": {
      "count": 0,
      "median": null,
      "max": null
    }
  },
  "exchange_timestamp_required_for_context": true
}

## Duplicate and out-of-order report

{
  "duplicate_trade_keys": 0,
  "out_of_order_trades": []
}

## Blocking reasons

- trades
- aggressor_side_mapping
- venue_oi
- mark_price
- index_price
- symbols
- raw_rebuild_inputs
- seven_day_capture

No formal Phase 2 Timing Study may run until all required checks pass after at least seven continuous days of auditable raw capture.

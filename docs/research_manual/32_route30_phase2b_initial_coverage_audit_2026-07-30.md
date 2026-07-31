# Route30 Phase 2A Coverage Audit

Decision: `E_COLLECTION_OR_SAMPLE_INSUFFICIENT`.

`formal_timing_study_run=false`; this audit does not create timing events, transitions, factors, thresholds, or strategy logic.

## Required checks

{
  "trades": true,
  "aggressor_side_mapping": true,
  "venue_oi": true,
  "mark_price": true,
  "index_price": true,
  "symbols": true,
  "raw_rebuild_inputs": true,
  "seven_day_capture": false,
  "no_malformed": true,
  "duplicates": true,
  "out_of_order": true
}

## Counts

{
  "trades": 435,
  "asset_context": 188,
  "bbo": 1215,
  "collector_events": 2,
  "malformed": 0,
  "duplicate_trade_keys": 0,
  "out_of_order_trades": 0,
  "disconnect_or_gap_events": 0
}

## Symbol coverage

{
  "BNB": {
    "trade": {
      "records": 46,
      "exchange_timestamp_records": 46,
      "capture_timestamp_records": 46,
      "exchange_start_ms": 1785425601923,
      "exchange_end_ms": 1785425706897,
      "capture_start_ms": 1785425667448,
      "capture_end_ms": 1785425707389,
      "capture_lag_ms": {
        "count": 46,
        "median": 14278.0,
        "max": 65525
      }
    },
    "asset_context": {
      "records": 47,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 47,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": 1785425667463,
      "capture_end_ms": 1785425713937,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 82,
      "exchange_timestamp_records": 82,
      "capture_timestamp_records": 82,
      "exchange_start_ms": 1785425669678,
      "exchange_end_ms": 1785425713863,
      "capture_start_ms": 1785425670145,
      "capture_end_ms": 1785425714339,
      "capture_lag_ms": {
        "count": 82,
        "median": 494.5,
        "max": 879
      }
    }
  },
  "BTC": {
    "trade": {
      "records": 210,
      "exchange_timestamp_records": 210,
      "capture_timestamp_records": 210,
      "exchange_start_ms": 1785425662179,
      "exchange_end_ms": 1785425713059,
      "capture_start_ms": 1785425667491,
      "capture_end_ms": 1785425713682,
      "capture_lag_ms": {
        "count": 210,
        "median": 520.5,
        "max": 5312
      }
    },
    "asset_context": {
      "records": 47,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 47,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": 1785425667508,
      "capture_end_ms": 1785425713936,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 430,
      "exchange_timestamp_records": 430,
      "capture_timestamp_records": 430,
      "exchange_start_ms": 1785425667055,
      "exchange_end_ms": 1785425713863,
      "capture_start_ms": 1785425667659,
      "capture_end_ms": 1785425714338,
      "capture_lag_ms": {
        "count": 430,
        "median": 482.0,
        "max": 876
      }
    }
  },
  "ETH": {
    "trade": {
      "records": 116,
      "exchange_timestamp_records": 116,
      "capture_timestamp_records": 116,
      "exchange_start_ms": 1785425648719,
      "exchange_end_ms": 1785425713467,
      "capture_start_ms": 1785425667572,
      "capture_end_ms": 1785425713935,
      "capture_lag_ms": {
        "count": 116,
        "median": 533.0,
        "max": 18853
      }
    },
    "asset_context": {
      "records": 47,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 47,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": 1785425667582,
      "capture_end_ms": 1785425713936,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 419,
      "exchange_timestamp_records": 419,
      "capture_timestamp_records": 419,
      "exchange_start_ms": 1785425667055,
      "exchange_end_ms": 1785425713863,
      "capture_start_ms": 1785425667660,
      "capture_end_ms": 1785425714338,
      "capture_lag_ms": {
        "count": 419,
        "median": 482,
        "max": 877
      }
    }
  },
  "SOL": {
    "trade": {
      "records": 63,
      "exchange_timestamp_records": 63,
      "capture_timestamp_records": 63,
      "exchange_start_ms": 1785425646712,
      "exchange_end_ms": 1785425713059,
      "capture_start_ms": 1785425667611,
      "capture_end_ms": 1785425713706,
      "capture_lag_ms": {
        "count": 63,
        "median": 676,
        "max": 20899
      }
    },
    "asset_context": {
      "records": 47,
      "exchange_timestamp_records": 0,
      "capture_timestamp_records": 47,
      "exchange_start_ms": null,
      "exchange_end_ms": null,
      "capture_start_ms": 1785425667658,
      "capture_end_ms": 1785425713937,
      "capture_lag_ms": {
        "count": 0,
        "median": null,
        "max": null
      }
    },
    "bbo": {
      "records": 284,
      "exchange_timestamp_records": 284,
      "capture_timestamp_records": 284,
      "exchange_start_ms": 1785425667520,
      "exchange_end_ms": 1785425713391,
      "capture_start_ms": 1785425668239,
      "capture_end_ms": 1785425713851,
      "capture_lag_ms": {
        "count": 284,
        "median": 487.5,
        "max": 879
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
    "records": 435,
    "exchange_timestamp_records": 435,
    "capture_timestamp_records": 435,
    "exchange_start_ms": 1785425601923,
    "exchange_end_ms": 1785425713467,
    "capture_start_ms": 1785425667448,
    "capture_end_ms": 1785425713935,
    "capture_lag_ms": {
      "count": 435,
      "median": 541,
      "max": 65525
    }
  },
  "asset_context": {
    "records": 188,
    "exchange_timestamp_records": 0,
    "capture_timestamp_records": 188,
    "exchange_start_ms": null,
    "exchange_end_ms": null,
    "capture_start_ms": 1785425667463,
    "capture_end_ms": 1785425713937,
    "capture_lag_ms": {
      "count": 0,
      "median": null,
      "max": null
    }
  },
  "bbo": {
    "records": 1215,
    "exchange_timestamp_records": 1215,
    "capture_timestamp_records": 1215,
    "exchange_start_ms": 1785425667055,
    "exchange_end_ms": 1785425713863,
    "capture_start_ms": 1785425667659,
    "capture_end_ms": 1785425714339,
    "capture_lag_ms": {
      "count": 1215,
      "median": 484,
      "max": 879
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

- seven_day_capture

No formal Phase 2 Timing Study may run until all required checks pass after at least seven continuous days of auditable raw capture.

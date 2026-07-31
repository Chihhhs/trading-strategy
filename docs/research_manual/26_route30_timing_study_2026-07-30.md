# Route30 Minimal Timing Study

Decision: `3_current_data_and_time_granularity_insufficient`.

No Route30 change, filter, model, parameter search, paper/live change, or execution authorization change was made.

## Samples

{
  "all_events": 1134,
  "top5": 880,
  "top1": 254,
  "matched_controls": 428,
  "unmatched_controls": 706,
  "by_split": {
    "discovery": 683,
    "confirmation": 201,
    "oos_diagnostic": 250
  }
}

Leader events are rebuilt from the full fixed-38 universe: first rank crossing into top-5 and first crossing into top-1, with a 12-bar per-coin cooldown. They are not taken from the existing Route30 candidate ledger.

## Match quality

{
  "matched": 428,
  "match_rate": 0.37742504409171074,
  "constraints": [
    "same timestamp",
    "rank bucket",
    "momentum bucket",
    "volatility bucket",
    "BTC regime bucket"
  ],
  "sector": "unavailable"
}

## Transition rule

Each pre-leader transition is the first of two consecutive completed 4h observations satisfying a fixed descriptive state: rank decreases, residual price return is positive, volume ratio is at least 1.5x, absolute OI change is at least 5%, or funding percentile is outside the 25th–75th range. Route30 target status is measured across the full window. These are timing markers, not indicators or proposed filters.

## Lead-time distributions

{
  "oi": {
    "leader_lead_bars": {
      "count": 217,
      "mean": -0.6497695852534562,
      "median": -1.0,
      "p10": -6.0,
      "p90": 6.0
    },
    "control_lead_bars": {
      "count": 50,
      "mean": -0.64,
      "median": -1.0,
      "p10": -5.0,
      "p90": 4.0
    },
    "leader_lead_minutes": {
      "count": 217,
      "mean": -155.9447004608295,
      "median": -240.0,
      "p10": -1440.0,
      "p90": 1440.0
    },
    "control_lead_minutes": {
      "count": 50,
      "mean": -153.6,
      "median": -240.0,
      "p10": -1200.0,
      "p90": 960.0
    },
    "leader_early_share": 0.3640552995391705,
    "control_early_share": 0.38
  },
  "price": {
    "leader_lead_bars": {
      "count": 795,
      "mean": 1.3194968553459119,
      "median": 0.0,
      "p10": -3.0,
      "p90": 7.0
    },
    "control_lead_bars": {
      "count": 183,
      "mean": 0.06557377049180328,
      "median": 0.0,
      "p10": -4.0,
      "p90": 4.0
    },
    "leader_lead_minutes": {
      "count": 795,
      "mean": 316.6792452830189,
      "median": 0.0,
      "p10": -720.0,
      "p90": 1680.0
    },
    "control_lead_minutes": {
      "count": 183,
      "mean": 15.737704918032787,
      "median": 0.0,
      "p10": -960.0,
      "p90": 960.0
    },
    "leader_early_share": 0.49433962264150944,
    "control_early_share": 0.32786885245901637
  },
  "volume": {
    "leader_lead_bars": {
      "count": 456,
      "mean": -1.094298245614035,
      "median": -1.0,
      "p10": -7.0,
      "p90": 5.0
    },
    "control_lead_bars": {
      "count": 124,
      "mean": -1.0161290322580645,
      "median": -1.0,
      "p10": -7.0,
      "p90": 4.0
    },
    "leader_lead_minutes": {
      "count": 456,
      "mean": -262.63157894736844,
      "median": -240.0,
      "p10": -1680.0,
      "p90": 1200.0
    },
    "control_lead_minutes": {
      "count": 124,
      "mean": -243.8709677419355,
      "median": -240.0,
      "p10": -1680.0,
      "p90": 960.0
    },
    "leader_early_share": 0.3267543859649123,
    "control_early_share": 0.3629032258064516
  },
  "funding": {
    "leader_lead_bars": {
      "count": 218,
      "mean": -0.0963302752293578,
      "median": 0.0,
      "p10": -6.0,
      "p90": 6.0
    },
    "control_lead_bars": {
      "count": 68,
      "mean": -0.47058823529411764,
      "median": -1.0,
      "p10": -6.0,
      "p90": 6.0
    },
    "leader_lead_minutes": {
      "count": 218,
      "mean": -23.119266055045873,
      "median": 0.0,
      "p10": -1440.0,
      "p90": 1440.0
    },
    "control_lead_minutes": {
      "count": 68,
      "mean": -112.94117647058823,
      "median": -240.0,
      "p10": -1440.0,
      "p90": 1440.0
    },
    "leader_early_share": 0.41743119266055045,
    "control_early_share": 0.4264705882352941
  },
  "route30": {
    "leader_lead_bars": {
      "count": 175,
      "mean": -7.217142857142857,
      "median": -8.0,
      "p10": -12.0,
      "p90": -1.0
    },
    "control_lead_bars": {
      "count": 0,
      "mean": null,
      "median": null,
      "p10": null,
      "p90": null
    },
    "leader_lead_minutes": {
      "count": 175,
      "mean": -1732.1142857142856,
      "median": -1920.0,
      "p10": -2880.0,
      "p90": -240.0
    },
    "control_lead_minutes": {
      "count": 0,
      "mean": null,
      "median": null,
      "p10": null,
      "p90": null
    },
    "leader_early_share": 0.022857142857142857,
    "control_early_share": null
  }
}

## Left censoring

{
  "rank": {
    "transition": 919,
    "left_censored": 134,
    "no_transition": 81,
    "total": 1134
  },
  "price": {
    "transition": 931,
    "left_censored": 195,
    "no_transition": 8,
    "total": 1134
  },
  "oi": {
    "transition": 269,
    "left_censored": 599,
    "no_transition": 266,
    "total": 1134
  },
  "volume": {
    "transition": 578,
    "left_censored": 214,
    "no_transition": 342,
    "total": 1134
  },
  "funding": {
    "transition": 288,
    "left_censored": 554,
    "no_transition": 292,
    "total": 1134
  },
  "route30": {
    "transition": 225,
    "left_censored": 33,
    "no_transition": 876,
    "total": 1134
  }
}

Events whose first elevated state is already present at the `-12` bar boundary are left-censored and are not claimed as early transitions. Events with no transition remain a separate category.

## Regime consistency

{
  "0_to_1pct": {
    "events": 90,
    "factors": {
      "oi": {
        "count": 21,
        "mean": 1.4761904761904763,
        "median": 1.0,
        "p10": -6.0,
        "p90": 9.0
      },
      "price": {
        "count": 60,
        "mean": 1.4333333333333333,
        "median": 1.0,
        "p10": -3.0,
        "p90": 6.0
      },
      "volume": {
        "count": 33,
        "mean": -1.0606060606060606,
        "median": 0.0,
        "p10": -7.0,
        "p90": 7.0
      },
      "funding": {
        "count": 16,
        "mean": 0.875,
        "median": 0.0,
        "p10": -6.0,
        "p90": 7.0
      },
      "route30": {
        "count": 13,
        "mean": -5.461538461538462,
        "median": -6.0,
        "p10": -11.0,
        "p90": -1.0
      }
    }
  },
  "negative": {
    "events": 542,
    "factors": {
      "oi": {
        "count": 113,
        "mean": -0.9380530973451328,
        "median": -2.0,
        "p10": -6.0,
        "p90": 5.0
      },
      "volume": {
        "count": 210,
        "mean": -0.9142857142857143,
        "median": -1.0,
        "p10": -7.0,
        "p90": 5.0
      },
      "price": {
        "count": 380,
        "mean": 1.2789473684210526,
        "median": 0.0,
        "p10": -3.0,
        "p90": 7.0
      },
      "funding": {
        "count": 97,
        "mean": -0.08247422680412371,
        "median": -1.0,
        "p10": -6.0,
        "p90": 6.0
      },
      "route30": {
        "count": 70,
        "mean": -7.171428571428572,
        "median": -9.0,
        "p10": -12.0,
        "p90": -1.0
      }
    }
  },
  "ge_1pct": {
    "events": 485,
    "factors": {
      "volume": {
        "count": 204,
        "mean": -1.25,
        "median": -1.0,
        "p10": -8.0,
        "p90": 5.0
      },
      "price": {
        "count": 341,
        "mean": 1.3519061583577712,
        "median": 1.0,
        "p10": -3.0,
        "p90": 6.0
      },
      "oi": {
        "count": 73,
        "mean": -0.6712328767123288,
        "median": -1.0,
        "p10": -7.0,
        "p90": 6.0
      },
      "funding": {
        "count": 105,
        "mean": -0.2571428571428571,
        "median": 0.0,
        "p10": -6.0,
        "p90": 5.0
      },
      "route30": {
        "count": 88,
        "mean": -7.590909090909091,
        "median": -8.0,
        "p10": -12.0,
        "p90": -1.0
      }
    }
  },
  "missing": {
    "events": 17,
    "factors": {
      "oi": {
        "count": 10,
        "mean": -1.7,
        "median": -4.0,
        "p10": -8.0,
        "p90": 9.0
      },
      "price": {
        "count": 14,
        "mean": 1.1428571428571428,
        "median": 1.0,
        "p10": -6.0,
        "p90": 7.0
      },
      "volume": {
        "count": 9,
        "mean": -1.8888888888888888,
        "median": -1.0,
        "p10": -8.0,
        "p90": 5.0
      },
      "route30": {
        "count": 4,
        "mean": -5.5,
        "median": -5.5,
        "p10": -10.0,
        "p90": -1.0
      }
    }
  }
}

## Conclusion

The available 4h OHLCV plus cross-venue OI/funding proxies do not establish reliable temporal precedence. The data and time granularity are insufficient to distinguish leader formation from confirmation. Minute-level trades, L2, venue-level OI, and liquidation data are required before further Route30 research.

## Event timelines

The complete per-event positive/control timelines are stored in `data/research_artifacts/route30_timing_study.json`; aggregate values are not used to replace the event ledger.

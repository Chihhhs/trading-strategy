# Leverage Unwind Proxy Event Study v1

## Hypothesis

An unusually large decline in open interest, accompanied by an unusually large
15-minute volume bar and a directional price move, identifies a leverage-unwind
episode followed by short-horizon mean reversion.

This is a proxy study. OI + volume + price cannot identify forced liquidations,
so a positive result cannot be described as proof of liquidation causality.

## Frozen event definition

- OI: daily observations; event OI change is below the 10th percentile of the
  preceding 30 daily OI changes.
- Volume: 15m quote volume, or `close * base volume` if quote volume is absent;
  event volume is above the preceding 30 days (2,880 bars) 99th percentile.
- Direction: negative event-bar return is `long_unwind`; positive is
  `short_unwind`.
- Cooldown: one hour per coin.
- Targets: 15m, 30m, and 1h exact future bars. 5m is unavailable because the
  current price fixture is 15m. The report retains a 5m field as unavailable.

## Results

Run with:

```powershell
python backtest/leverage_unwind_event_study.py `
  --price-path data/historical_prices/binance_15m_90d_BTC_ETH_SOL_BNB.json `
  --derivatives-path data/derivatives/bybit_oi_binance_funding_basis_240d_BTC_ETH_BNB.json
```

Run on the existing overlapping fixture (BTC/ETH/BNB, 2026 only): 15 events
were detected, with 12 `long_unwind` and 3 `short_unwind` events. The proxy
reversion return was:

| Direction | 15m mean | 30m mean | 1h mean | 1h positive rate |
| --- | ---: | ---: | ---: | ---: |
| long unwind | +37.5 bps | +35.5 bps | +70.9 bps | 91.7% |
| short unwind | -15.0 bps | -35.3 bps | -41.3 bps | 0.0% |
| high-volume baseline | +12.8 bps | +15.7 bps | +21.2 bps | 58.4% |

The long side is directionally interesting, but the short side contradicts
the hypothesis and has only three events. The result is not evidence that
liquidations caused the moves; it is compatible with ordinary high-volume
trend continuation or a noisy OI proxy. The output is a research artifact,
not a strategy or execution authorization.
Results must be read by direction, coin, and year against the matched
high-volume baseline. The current fixtures cover only a short overlapping
period and daily OI; they are not sufficient for a multi-year robustness claim.

## Decision rule

`HOLD` unless the effect is positive after a predeclared cost model, survives a
fresh time-ordered OOS period, and is directionally consistent across coins and
years. No result from this study changes live configuration.

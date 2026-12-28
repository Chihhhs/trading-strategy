# BTC Two-Layer Strategy Research Design

Status: research-only. This experiment does not register a strategy and does
not modify paper/live configuration, execution authorization, ledgers, or
exchange behavior.

## Objective

Test whether a slow BTC direction context improves two short-term entry setups
without searching for a single universal strategy. The long layer produces
only `long`, `short`, or `neutral` context. The short layer owns entries,
structure-invalidating stops, and fixed 1.5R/2R targets.

## Frozen first experiment

- Source: BTC 15m OHLCV, point-in-time fixture fingerprinted in the JSON output.
- Derived bars: complete UTC 1h, 4h, and 1d buckets only; incomplete boundary
  buckets are discarded.
- Split: chronological 60% IS, 20% validation, 20% OOS.
- Costs: 4.5 bps fee and 2 bps slippage per side, constant for every run.
- Entries: S/R Flip Retest and False Breakout Reclaim, evaluated separately.
- Entry timeframes: 15m and 1h from the same PIT 15m source. 5m is a data
  coverage gap and is not backfilled with a different fixture.
- One event produces at most one trade; trades for one entry setup do not
  overlap. Baseline and filtered results use the same event ledger.
- Stops: pivot/sweep structure invalidation plus a fixed 0.2 ATR buffer.
- Targets: exactly 1.5R and 2R; no parameter sweep.

## Regime layer

At each entry, only higher-timeframe bars completed before the entry bar are
eligible. Each 4h and 1d context uses fixed EMA20/EMA50 alignment and a
20-bar prior range structure check. Both higher timeframes must agree for a
directional bias; otherwise the output is neutral. ATR/close is reported as a
volatility state but does not create an entry. OI and funding are explicitly
deferred to a later secondary-filter experiment because the phase-1 contract
must remain a clean price/structure comparison.

## Comparisons and diagnostics

For each setup/timeframe/target, compare baseline versus the directional bias
filter on net R, expectancy, win rate, max drawdown, trade count, costs, exit
reasons, direction, regime, and month. The report must be read by split, and
month/regime concentration must be checked before interpreting any positive
number. A single best parameter or a positive aggregate is not an edge claim.

## Failure rules and next step

Insufficient OOS trades, negative after-cost OOS expectancy, unstable direction
or month concentration, and improvement caused only by removing most trades are
failure/hold reasons. If this phase is inconclusive, the next experiment is
only the most informative single direction: obtain a fresh PIT BTC 5m fixture
and repeat the unchanged 15m/1h contract with 5m added, without adding OI,
funding, order flow, or parameter search.

Run:

```powershell
$env:PYTHONPATH = "src"
python backtest/btc_two_layer_research.py `
  --data-path data/historical_prices/binance_15m_90d_BTC_ETH_SOL_BNB.json `
  --output data/research_artifacts/btc_two_layer_research_2026-07-31.json
```

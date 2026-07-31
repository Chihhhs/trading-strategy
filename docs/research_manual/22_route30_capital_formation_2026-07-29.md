# Route30 capital-formation event study

Date: 2026-07-29

## Decision

`measurement_only`: the implementation produces a research ledger and
cross-venue derivative proxy summaries. It does not change Route30, paper
state, live configuration, or `execution_authorized`.

## Hypothesis

Observable capital-formation proxies may appear before a coin becomes a
Route30 relative-strength leader and may reduce Initial Failure. The event
study distinguishes price/volume evidence from Bybit OI and Binance
funding/basis proxies; neither is treated as Hyperliquid Order Flow.

## Contract

The command is:

```powershell
python backtest/route30_capital_formation_study.py
```

It loads the fixed Hyperliquid 38-coin 1h fixture, resamples to 4h, and
reproduces the frozen Route30 signal contract without importing
`backtesting.py`. It records Route30 target changes and preleader candidates
with rank greater than five. Candidate events have a six-bar per-coin
cooldown.

Features are causal at the decision close:

- 3/6/12/24-bar momentum, 42-bar trend, volatility, rank, market breadth,
  and BTC trend;
- 24-bar volume ratio;
- prior completed UTC-day OI change, funding rate/z-score, and basis proxy;
- future 1/3/6-bar raw return, market-residual return, rank improvement, and
  same-timestamp/same-rank-bucket matched residual control.

The current fixture has no explicit sector map, so sector breadth is recorded
as unavailable rather than inferred from coin names.

## First diagnostic result

The artifact is
`data/research_artifacts/route30_capital_formation_study.json`.

- 7,299 total events: 261 Route30 entries and 7,038 preleader candidates.
- Route30 entry events in discovery: 152; Initial Failure: 30, or 19.7%.
- Route30 discovery 6-bar residual return: approximately `+0.71%`; matched
  residual excess: approximately `+0.69%`.
- Confirmation 6-bar residual return: approximately `+3.36%`; matched excess:
  approximately `+3.53%`.
- The known-fixture diagnostic OOS 3-bar raw and residual returns were
  negative; this is not a fresh OOS boundary and cannot support promotion.
- `Price up + OI up` had 561 discovery, 196 confirmation, and 223 diagnostic
  OOS proxy events. Its 6-bar matched excess was positive in discovery and
  confirmation but not stable enough for a filter decision.
- `Price up + OI down` had positive confirmation residual return, but it is
  only a squeeze proxy and not proof of short covering.
- Volume expansion did not show a stable matched increment across all splits.

These are descriptive results only. Thresholds are frozen in the script and
were not selected from the reported OOS section.

## Data limitations

- OI is Bybit data; funding and basis are Binance data.
- Cross-venue alignment uses the prior completed UTC day to avoid same-day
  aggregate leakage.
- The price fixture and its known benchmark have already been inspected;
  the 60/20/20 OOS section is diagnostic, not promotion evidence.
- No liquidation tape or validated aggressor-side mapping is included.
- Hyperliquid trades/L2 capture remains an independent raw-data workflow under
  `data/research/order_absorption_v1/` and
  `data/research/persistent_order_execution_v1/`; it is not mixed into this
  4h proxy artifact.

## Next validation

Obtain a fresh fingerprinted price/derivatives boundary, then repeat the
single-factor event study with the same thresholds and matched controls. Only
after a factor reduces Initial Failure, improves residual return in
confirmation and fresh OOS, survives costs, and avoids coin/regime
concentration may it receive an isolated Route30 replay. No composite OI,
Funding, and Volume filter is authorized by this report.

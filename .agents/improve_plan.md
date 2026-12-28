# Improve Plan For Agents

Last updated: 2026-07-16

This is the active execution queue. Historical results and detailed research backlogs belong in `docs/research_manual/` and `.agents/current_decisions.md`.

## Research direction reset (2026-07-26)

- Active new-alpha sequence is `order_absorption_v1` followed by
  `persistent_order_execution_v1`: collect isolated raw Hyperliquid records,
  validate each data contract, then run each predeclared event study. The
  persistent-flow replay is now implemented but remains `HOLD` until the
  failed capture segment is separated and clean historical/OOS evidence exists.
  A clean derived segment now passes raw QA, but remains underpowered with no
  complete 15-minute outcomes.
- Existing research routes and candidates remain immutable evidence but are
  archived for this direction reset; do not tune or wire them into paper/live.
- Live Trend configuration, paper ledgers, protection, and execution
  authorization are unchanged.

## Current Spec

Task class: strategy architecture, with live-safety documentation impact.

Goal:

- Keep live runtime safety first.
- Make current research decisions unambiguous for agents.
- Separate `optimize_existing_trend` from `new_alpha_research`.
- Prevent stale strategy evidence from being treated as live promotion authority.

Mode authority: `.agents/research_modes.md` defines baseline ownership and promotion paths. Protection reliability, execution, and observability remain shared live-safety work rather than a strategy-research mode.

Non-goals:

- Do not change live strategy config.
- Do not change TP/SL, signal, or exit policy in this documentation task.
- Do not promote `intraday_momentum`, funding/basis, or trend variants to paper/live.

## P0: Complete, Operationally Verified

Protection reliability and run-summary observability are implemented.

- Unknown, ambiguous, missing, or unverified protection blocks new entry.
- Protection repair/verification outcomes and entry blockers are recoverable from events and position snapshots.
- Run summaries include strategy fingerprint, universe, costs, protection statuses, blocker counts, turnover, exit reasons, MFE/MAE, and drawdown when available.

Before any paper or live operation, run the live regression suite and inspect the resulting runtime evidence. Do not open a new P0 implementation task unless a failing test or runtime record identifies a concrete safety gap.

```bash
python -m unittest tests.test_live
python -m compileall src tests
```

## P1: Complete, Observe-Only Decision Record

- `live.decision.Decision` records allowed/action, ordered reason codes, signal
  context, BTC regime, Market Context, and safety blockers.
- `decision_observed` events and schema-v3 run summaries record skips, order
  attempts, order outcomes, protection failures, and opened positions after a
  signal exists.
- Market Context records a hypothetical allow/block result only. It does not
  gate entries or alter order, TP/SL, protection, sizing, or configuration.
- Tests cover warmup annotation, combined blockers, summary aggregation, and
  proof that observe-only recording does not place an order.

Normal paper/live runs now collect evidence for future research hypotheses.
Activation remains subject to the canonical live-like trend gate and a separate
live-safety review.

Paper market data may be cached while online and replayed only when an online
fetch fails. This permits pending observation horizons to resolve from already
captured bars during offline operation; it cannot create a new bar, use a
cached price for an entry, or affect live mode.

Universe contract (2026-07-16): `apps/live_config.py` fixes live entry
scanning to 38 coins: the 20 still-active members of the historical reference
plus 18 currently active Hyperliquid perps selected from the market-cap
ranking. `paper_collector` loads every active Hyperliquid perp from `meta` for
broader data collection. `paper_runner` observes signals, Decisions, and Market
Context without positions; `paper_execution_runner` is the isolated fixed-38
simulation. Paper and live prefer Hyperliquid K-lines and prices.
contract. Binance USDⓈ-M Futures is an explicit per-coin fallback only when
Hyperliquid market data is unavailable; its cache is source-tagged. Data coverage does not make a coin executable on Hyperliquid;
the exchange eligibility gate remains required before any order attempt.
Live unit tests write any unmocked event records only to an OS temporary
directory, never to `data/trade_history`.
Only the fixed-38 paper execution profile can create simulated positions; its
cap is the same two positions as live. Collector and observer have no position capacity.

## Complete: Live Safety Fixes And Cleanup (2026-12-28)

- Paper/live closed trades record `exit_time` again. It had been empty since
  `565a5fc`, which disabled the daily-loss limits, loss-streak breaker, and
  coin cooldown. `max_consecutive_losses` now counts a streak, not all losses
  in seven days.
- A failed positions/open-orders read aborts the cycle instead of being read
  as "no positions" or "no protection".
- Order roles use Hyperliquid `orderType`; unidentified reduce-only orders on
  an open position are `protection_unknown` and are never auto-canceled.
- A filled entry whose protection fails is tracked as `repair_failed` and
  stops further entries in that cycle.
- `close_pending` clears if the position is still open, reversed exchange
  positions are re-adopted, `orderStatus` is unwrapped, and entries use the
  exchange fill price and size.
- Paper positions now evaluate REVERSAL, ATR-trail, failure, and derivatives
  crowding exits on fresh K-lines (subject to their config flags). Funding is
  averaged per bar as in the backtest fixtures.
- Open decision: live still passes no K-lines to `update_positions()`, so those
  exits never run live. Enabling them needs paper evidence and an explicit
  live review. Paper applies the same +1R/+1.5R stop moves and
  `max_hold_days` exit as live.

## Complete: Entry Signals Match The Backtest Window (2026-12-28)

- Live and paper entries, and their BTC filter, use completed candles only.
  They previously re-scored the forming daily bar every cycle.
- Entry loads 150 completed bars (60 before) and requires at least 61. With 60,
  the price-position and ROC-60 filters silently returned neutral values.
- A completed-bar signal stays valid all day. Entry is skipped as
  `price_beyond_stop` when price is already through the stop, and size never
  exceeds the size computed at the signal close.
- Paper signal-observation outcomes resolve on completed bars only. Earlier
  observations were anchored on forming bars and are not comparable.
- Scoring, stop placement, and exits are unchanged. Known remaining gap: live
  can enter at any time during the day, while the backtest enters at the close.
- This is a parity fix, not evidence of edge; the canonical baseline gate has
  still not passed.

## Complete: Module Cleanup

- Removed obsolete versioned and app compatibility wrappers.
- Removed `core` re-export modules after moving every internal caller to
  `shared/`, `strategies/`, or `positions/`.
- Kept canonical runners, persisted schemas, and the public `legacy_unified`
  negative-control strategy unchanged under `strategies/`.
- Validated with the full test suite, syntax checks, a canonical trend
  backtest, and `git diff --check`.

## Deferred Research

- Clean-room cross-sectional strength: typed experiment support is implemented, but both the raw and breadth-gated versions are rejected. Keep them research-only; do not tune further on the inspected 1000-day fixture.
- Independent search: the 4h 14-day cross-sectional momentum family also passed fixed-contract and exchange-rounded replay. A resumable, fail-closed, fixed-ten-asset paper ledger is implemented with no order API. Collect forward paper observations next; do not change live config or place exchange orders.
- Trend: fixed 38-coin attribution supports one RSI-ceiling diagnostic. It improved the relative 120/180/240d windows but is not promotable because of a four-trade 120d sample and 240d coin concentration. Next action is one stricter OOS/absolute-performance validation only; no paper/live change.
- Short-cycle alpha: `intraday_momentum` remains a negative control; VWAP is research-only. Follow the frozen OOS and random-baseline process in `docs/research_manual/08_short_cycle_strategy_diagnosis_2026-07-14.md`.
- Entry quality: Routes 38-40 are isolated forward ledgers for two-bar leader persistence, a higher switch margin, and a longer trend confirmation. Routes 41-44 are backtest-only follow-ups for momentum floors, volatility-normalized ranking, and re-entry cooldown; they beat Route 30 on the inspected holdout but are not fresh OOS evidence. Keep Route 30/31 unchanged, validate 30/41/42/43 on a newly fingerprinted boundary, and preserve `execution_authorized=false` until the documented forward gate is met.
- Funding, basis, OI, and L2 remain context or observe-only inputs. See `.agents/current_decisions.md` for their evidence and constraints.

## Do Not Revisit Without New Evidence

- Live `intraday_momentum` override.
- Simple cooldown-only intraday promotion.
- Breakout continuation as primary short-cycle alpha.
- Volatility expansion as primary short-cycle alpha.
- Adaptive ATR trail promotion.
- Close-confirmed stop promotion.
- Intrabar stop-first as an intraday improvement.
- Standalone funding/basis carry execution.

## Validation Checklist

For documentation-only `.agents` updates:

```bash
git diff --check
rg "~/.hermes|unified_framework|FVG|STRATEGY_OVERRIDES|intraday_momentum.*live" .agents
```

For code or behavior updates:

```bash
python -m unittest tests.test_live
python -m compileall src tests
```

For backtest changes:

```bash
python backtest/backtest_runner.py --coins BTC,ETH --strategy trend --max-days 240
```

For short-cycle research:

```bash
python backtest/backtest_runner.py --short-cycle-alpha-report --coins BTC,ETH,SOL,BNB --data-path data/historical_prices/binance_15m_90d_BTC_ETH_SOL_BNB.json --max-days 8640 --fee-bps 4.5 --slippage-bps 2 --bucket-count 5 --random-baseline-runs 50 --short-cycle-splits rolling_30,train60_test30 --short-cycle-min-events 100 --short-cycle-focus-alpha intraday_vwap_reversion
```

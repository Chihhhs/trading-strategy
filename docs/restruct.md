# Restructure Notes

## Goals

- Make `src/trading_strategy/` the only reusable code location.
- Keep top-level folders focused on entrypoints, not business logic.
- Remove versioned and research scripts that caused duplicate logic and path confusion.

## Key Decisions

- `src/trading_strategy/` remains a package folder because Python's `src` layout needs a package root.
- The old top-level `strategy/` folder was renamed in role to `apps/` to avoid confusion with the package name.
- `apps/` now contains only thin runners, bootstrap glue, and compatibility wrappers.
- `backtest/` contains only the canonical runner.

## Canonical Entry Points

```bash
python apps/runners/live_runner.py --live
python apps/runners/paper_runner.py
python apps/runners/momentum_shadow_runner.py
python backtest/backtest_runner.py --coins BTC,ETH --strategy trend --max-days 240
```

## App Imports

- `apps/runners/live_runner.py` does not implement trading logic itself; it bootstraps `trading_strategy.live.main`.
- `apps/runners/momentum_shadow_runner.py` emits isolated cross-sectional targets and advances a resumable fixed-unit paper ledger; it has no exchange-order path and always records `execution_authorized=false`.
- `apps/runners/paper_collector.py` caches every active Hyperliquid market without decisions or positions; `apps/runners/paper_runner.py` observes Decisions and Market Context; `apps/runners/paper_execution_runner.py` simulates the fixed live 38-coin contract. Each profile has a separate state and event-log directory.
- `apps/live_config.py` remains an app-side override file and mutates `trading_strategy.live.config`.
  Its `LIVE_UNIVERSE` is the fixed 38-coin runtime entry contract (frozen
  2026-07-16); it is not a daily market-cap refresh and must be changed only
  through an explicit live-universe review.

In other words: `apps/` still imports from `src/trading_strategy/`, but it should stay thin and not become the home for reusable business logic.

## Reusable Modules

Current reusable module layout:

- `src/trading_strategy/shared/`
  - generic reusable helpers
  - `risk.py`
  - `state.py`
  - `trade_history.py`
- `src/trading_strategy/strategies/`
  - strategy registry and shared strategy interface
  - trend and research-only pullback/Fibonacci strategy implementations
- `src/trading_strategy/positions/`
  - position lifecycle snapshots / status
  - trend stop, trailing, and failure helpers
- `src/trading_strategy/backtest/`
  - reusable backtest package
  - `cross_sectional.py` evaluates portfolio-ranked strategies that cannot be represented by the per-coin engine
  - `independent_lab.py` is an isolated research harness with direct public-data fixtures, locked holdouts, and no paper/live adapter
  - `overlapping_momentum.py` exposes the approved shadow candidate through the typed experiment adapter
- `src/trading_strategy/backtest/order_absorption.py`
  - research-only normalization and append-only record helpers for the
    `order_absorption_v1` data contract
- `src/trading_strategy/backtest/persistent_order_execution.py`
  - research-only normalization and append-only record helpers for the
    `persistent_order_execution_v1` data contract
- `src/trading_strategy/experiments/`
  - typed experiment specs, JSON manifest validation, result and promotion contracts
  - adapters translate one validated spec into backtest or approval-gated paper execution
  - research artifacts, isolated paper candidate sessions, and manual-only live-review bundles
- `src/trading_strategy/live/`
  - live runtime package
  - append-only Hyperliquid L2 observations; these remain observe-only research evidence
  - paper-mode K-line cache: online fetches merge timestamped bars locally;
    an offline paper run may replay only those cached bars to resolve pending
    observations. Live never falls back to cached market data.
  - paper market reads prefer Hyperliquid. If a coin lacks Hyperliquid price
    or K-lines, paper alone may use the Binance USDⓈ-M Futures fallback and
    tags that coin's cache with the actual source; live never does this.
  - entry signals and the BTC filter use completed candles only. Entry loads 150
    of them and skips a coin with fewer than 61, because the 60-bar entry
    filters need 61. Position exits keep their own window with the current bar.
- `src/trading_strategy/live/decision.py`
  - pure, reason-coded entry-decision records and Market Context annotations
  - observe-only: it must not gate orders, sizing, TP/SL, or protection
- `src/trading_strategy/market_data.py`
- `src/trading_strategy/market_context.py`
- `src/trading_strategy/hyperliquid.py`
- `src/trading_strategy/indicators.py`

## Module Boundaries

- Shared state, risk, and trade-history helpers live in `shared/`.
- Strategy entry and exit policy logic lives in `strategies/`.
- Position lifecycle helpers live in `positions/`.
- `strategies/legacy_unified_helpers.py` contains the retained legacy strategy implementation only.
- Experiment orchestration belongs in `experiments/`; strategy-specific parameters belong beside strategy definitions.
- Strategies with the `cross_sectional` capability are routed by the backtest adapter to a portfolio evaluator; they are not silently approximated as independent per-coin signals.
- `market_context.py` is a research-only, causal classifier used by the backtest trend wrapper; it must not alter live behavior without a separate review.
- `order_absorption_v1` is a separate data-capture and event-study contract. It
  must not consume legacy paper/live ledgers or feed the live engine directly.
- `persistent_order_execution_v1` is a separate trade-flow capture and
  event-study contract. It must not consume `order_absorption_v1`, legacy
  paper/live ledgers, or feed the live engine directly.

## Cleanup Performed

- Removed old research/versioned backtest scripts from `backtest/`.
- Removed old helper and monitor scripts from the former `strategy/` area.
- Removed obsolete versioned backtest wrappers.
- Restricted `sys.path.insert(...)` to runner entrypoints.

- Removed the dead legacy paper loop from `paper.py`, unused indicators, the
  unused `backtest/adapters.py`, and two duplicate copies of
  `1000d_50coins.json`; `data/historical_prices/` holds the canonical one.
- `live/market.py` has one parser each for Binance K-lines and tickers.

## Validation

- Imported `trading_strategy.shared`, `trading_strategy.strategies`, `trading_strategy.positions`, `trading_strategy.live`, `trading_strategy.paper`, `trading_strategy.backtest`.
- Ran paper reset through runner and legacy wrapper.
- Ran offline backtest smoke test from local historical JSON.
- Ran live `--report` through the runner to verify wrapper wiring.

## Experiment Dependency Direction

`runner -> experiments -> strategies/backtest/paper` is the allowed direction. Strategies do not import experiment runners, and live does not consume research manifests. `StrategyDefinition` describes a strategy's typed parameters and capabilities; `ExperimentSpec` is the research/paper setting truth; adapters are the only layer that translates it into environment-specific configuration.

Canonical experiment commands and promotion semantics are documented in `docs/experiment_workflow.md`.

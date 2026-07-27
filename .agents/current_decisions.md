# Current Decisions For Agents

Last updated: 2026-07-24

Purpose: this file is the current decision register for repo agents. Prefer it over older narrative sections in `.agents/improve_plan.md` or historical research docs when deciding what is allowed next.

Research modes are defined in `.agents/research_modes.md`: `optimize_existing_trend` is the only path that can improve the current live Trend strategy; `new_alpha_research` has independent baselines and approval.

## Operating Rules

- Exchange positions and exchange open orders are the live truth. Local state files are cached context, not authority.
- Runtime config is the active strategy truth. Do not infer live intent from stale `live_state.json.params`.
- Research reports may summarize evidence, but they must not overwrite live or paper state.
- Live uses the fixed 38-coin `LIVE_UNIVERSE` in `apps/live_config.py`: the
  20 still-active historical members plus the 2026-07-16 market-cap leaders
  that have active Hyperliquid perps. It is a deliberate static contract, not
  a daily ranking. Future paper work is split: `paper_collector` refreshes all
  active Hyperliquid market data, `paper_runner` observes Decisions and Market
  Context without positions, and `paper_execution_runner` simulates only the
  fixed live 38 universe in its own state directory. The prior mixed paper
  directory is retained as legacy evidence and must not be used for evaluation.
  Do not substitute
  the old 3-coin override or the historical 50-coin research fixture for live.
- Paper and live prefer Hyperliquid market data for the fixed 38-coin universe.
  A coin with missing Hyperliquid price or K-lines may fall back to Binance USDⓈ-M
  Futures, with its paper cache marked per coin by the source actually used.
  Market-data coverage does not establish
  Hyperliquid order eligibility: execution must separately verify that a coin
  is active and tradable on Hyperliquid before submitting an order.
- Live unit-test event records are isolated in an OS temporary directory; do
  not treat them as paper or live observation evidence.
- Only `paper_execution_runner` can create simulated positions; it is capped at
  the same two positions and fixed 38-coin universe as live. Collector and
  observer never create positions, so their coverage cannot be blocked by capacity.
- Live entry is blocked when protection status is unknown, ambiguous, or unverified.
- Unknown or ambiguous protection orders must not be automatically canceled or replaced.
- Strategy promotion path is always: research -> cost-adjusted backtest -> gate -> bounded paper observation -> explicit live review.
- No research candidate may change live config without a separate live-safety review.

## Research Direction Reset (2026-07-26)

- The active new-alpha sequence starts with `order_absorption_v1` and then
  `persistent_order_execution_v1`. Each owns append-only public Hyperliquid
  records, a separate event ledger, and an independent QA decision.
- Prior Trend diagnostics, Routes 30-44, Route 37, intraday/VWAP,
  cross-sectional, funding/basis, and legacy microstructure observations are
  archived evidence for this direction reset. They are not new baselines and
  must not be tuned, wired, or promoted unless explicitly reopened.
- This reset does not change the current live Trend runtime, paper ledgers,
  protection rules, or `execution_authorized` state.

## Current Work Priority

| Priority | Area | Current decision | Allowed next action | Evidence |
|---|---|---|---|---|
| P0 | Protection reliability | Implemented and safety-critical. Unknown, ambiguous, missing, or unverified protection blocks entry. The current state snapshot has three protected positions and six managed protection orders; its last event summary is older, so do not call it fresh operational evidence. | Before paper/live operation, run regression tests and inspect the current run's events. Open new work only for a concrete failing safety case. | `docs/research_manual/05_dual_track_execution.md`, live tests |
| P0 | Run summary observability | Implemented. Summary exposes blockers, positions, protection state, fee/slippage, turnover, exit reasons, MFE/MAE, and drawdown when available. | Validate each operational run; do not expand schema without a demonstrated observability gap. | `docs/research_manual/05_dual_track_execution.md` |
| P1 | Live decision architecture | Implemented in observe-only mode. Each signal path emits a reason-coded `Decision` event and summary aggregation without changing entry behavior. Live uses the frozen 38-coin contract; paper loads every active Hyperliquid perp and source-tags any per-coin fallback cache. Paper-mode K-line cache may resolve pending observations while offline; it never supplies a live decision or entry price. | Continue collecting paper observations through `apps/runners/paper_runner.py`; keep Hyperliquid execution eligibility explicit and do not equate fallback data coverage with order eligibility. | `apps/live_config.py`, `apps/runners/paper_runner.py`, `src/trading_strategy/live/decision.py`, `src/trading_strategy/live/market.py`, Hyperliquid public `meta` |
| P1 | Live market context | Implemented as a hypothetical annotation in `Decision`; it is not a live gate. | Compare observed hypothetical outcomes only after enough normal-run samples exist. | `src/trading_strategy/live/decision.py`, `docs/research_manual/09_trend_market_context_candidate.md` |
| Complete | Module cleanup | Removed obsolete app/versioned wrappers and the `core` package. Shared helpers now live in `shared/`, strategy hooks in `strategies/`, and position helpers in `positions/`. | Keep canonical runner commands and persisted schemas stable. Retain the public `legacy_unified` negative-control strategy under `strategies/`. | `docs/restruct.md`, live/backtest tests |
| P1 | Trend strategy | Fixed live-38 research baseline and one RSI-ceiling diagnostic are complete. The candidate improves all three relative windows but has an insufficient 120d sample and concentrated 240d gains. | Run one stricter OOS/absolute-performance and concentration validation only. Do not create an observer, paper, or live candidate. | `docs/research_manual/11_live_trend_38_entry_quality_diagnostic_2026-07-17.md` |
| P1 | 4H Trend Pullback Fib | Baseline and 26 one-factor variants were replayed. Fib 0.236 + fixed RR looked positive on the inspected five-coin fixture, but failed on five excluded coins; no robust OOS edge is established. | Preserve all variants as research evidence. No paper/live wiring; any reopening needs a newly fingerprinted temporal OOS boundary and matched canonical Trend comparison. | `docs/research_manual/22_trend_pullback_fib_4h_2026-07-27.md`, `data/research_artifacts/trend_pullback_fib_optimization_2026-07-27.json`, `data/research_artifacts/trend_pullback_fib_unseen_universe_2026-07-27.json` |
| P1 | Trend market context | `optimize_existing_trend` research-only candidate: causal regime entry filter plus momentum-decay time limit. The active comparison contract is the fixed live 38-coin universe; prior 50-coin attribution remains historical evidence only. | Blocked: attribution produced no cross-fold hypothesis and neither 50-coin history nor 38-coin observation authorizes a gate. No shadow or promotion. | `experiments/live_trend_baseline_38.json`, `data/research_artifacts/trend_entry_attribution_50coin.json`, `docs/research_manual/09_trend_market_context_candidate.md` |
| P1 | Intraday momentum | `new_alpha_research`; rejected for paper/live. Keep only as a wiring baseline and negative control. | Measurement integrity, frozen short-cycle baselines, one-factor ablation, and research reports only. | `.agents/research_modes.md`, `docs/research_manual/08_short_cycle_strategy_diagnosis_2026-07-14.md` |
| P1 | Intraday turnover | Turnover reduction alone is not enough. Current issue is negative or weak raw edge plus 13 bps round-trip cost. | Collect per-trade diagnostics and compare frozen candidates. Do not promote if net PnL remains negative. | `docs/research_manual/08_short_cycle_strategy_diagnosis_2026-07-14.md` |
| P1 | VWAP reversion | Research candidate only. Recent 12/24-bar windows improved, older windows failed. | Test regime/session-conditioned variants with OOS and random baseline. | `docs/research_manual/08_short_cycle_strategy_diagnosis_2026-07-14.md` |
| P1 | Clean-room cross-sectional strength | `new_alpha_research`; v1 and breadth-gated v2 are rejected. V2 lowers drawdown but remains negative over 300/600 days and its latest window is not clean OOS after diagnosis. | Preserve as negative evidence. Reopen only with a genuinely new OOS period or forward observation; no paper/live wiring. | `docs/research_manual/12_clean_room_cross_sectional_strength_2026-07-17.md` |
| P1 | Cross-sectional momentum | The 4h 14-day market-neutral momentum portfolio passed development, normal/stressed anchors, locked holdout, fixed-unit accounting, and lot-size/minimum-notional replay. The exchange-constrained holdout returned +16.32% net with 7.43% max DD at 1,000 USDC. | Run only the isolated fixed-ten-asset paper ledger with `execution_authorized=false`; collect forward evidence. No exchange orders or live-config change until execution reconciliation, point-in-time review, and separate live-safety approval. | `docs/research_manual/14_cross_sectional_momentum_shadow_2026-07-17.md`, `data/research_artifacts/cross_sectional_momentum_fixed_unit_replay.json` |
| P1 | Clean-room 4h selector | Route 30 and the weaker volume-state Route 31 remain the validated 50-USDC paper baselines. Trade attribution showed initial failures dominate losing PnL; routes 32-34 failed the repeatedly inspected OOS benchmark, Route 35 found no incremental value from persistent volume/volatility expansion, and Route 36 found no development-consistent improvement from BTC-residual or cross-sectional excess momentum. Routes 38-40 are user-approved, isolated entry-quality forward ledgers on the new boundary; their known-fixture diagnostic replay did not beat Route 30, and Route 40 breached the stress drawdown boundary. Routes 41-44 are additional backtest-only hypotheses from the same review; they beat Route 30 on the inspected holdout, but this is not fresh OOS evidence. | Keep Route 30/31 unchanged. Keep Routes 38-44 research-only. Do not select or wire any route from the inspected fixture or current forward sample; first rerun Routes 30/41/42/43 on a newly fingerprinted OOS boundary under the same costs and gate. `execution_authorized` remains false. | `docs/research_manual/15_low_capital_route_log_2026-07-18.md`, `docs/research_manual/18_entry_quality_routes_2026-07-24.md`, `docs/research_manual/19_entry_quality_followup_2026-07-24.md`, `data/research_artifacts/backtesting_py_live38_4h_entry_quality_routes_2026-07-24.json` |
| P1 | Low-capital snowball research | Route 37's first clean-room feasibility baseline used a new 38-coin Hyperliquid snapshot. At 50 USDC it returned +3.97% under 10 bps stress on the locked 300-bar holdout, with -18.44% MTM drawdown and zero minimum-order skips; 25 USDC failed with -5.66% and 200 skips. The canonical live diagnostic was negative but used a different Binance fixture, timeframe, capital, leverage, and cost contract, so Route 37 has not yet been proven better than live. | First produce a same-input, matched-contract live-like comparison. Then run the predeclared 25/50/75/90% sizing grid only on a newly fingerprinted forward boundary; do not select on the inspected holdout. No paper/live wiring, exchange orders, or `execution_authorized=true`. | `docs/research_manual/16_low_capital_snowball_route_2026-07-22.md`, `data/research_artifacts/route37_capital_feasibility_baseline_holdout_2026-07-22.json`, `experiments/live_trend_baseline_38.json` |
| P2 | Funding/basis/OI | Monitor and research context. Not standalone live alpha. | Improve data coverage, test as blocker/confidence modifier, keep live disabled. | `docs/research_manual/07_carry_funding_basis_backtest.md` |
| P2 | L2/microstructure | Observe-only unless replay evidence proves value. | Collect spread, depth, imbalance, and adverse-selection diagnostics. | `docs/research_manual/06_alpha_discovery_plan.md` |
| P1 | Order absorption v1 | New active research direction. Raw trade/L2 capture is being established; no event study or execution approval exists. | Collect and QA isolated records under `data/research/order_absorption_v1/`; then freeze event thresholds and run a separate replay. | `docs/research_manual/20_order_absorption_v1.md` |
| P1 | Persistent order execution v1 | Event replay is implemented and remains research-only. The mixed capture has 2,926 trades and 336 retained collector-error rows from an earlier L2 normalizer bug. The derived clean segment has 1,244 trades, 12 events, and no 15m outcomes; its event replay remains `HOLD`. | Keep `HOLD`. Use the clean segment only for plumbing diagnostics, then obtain a complete point-in-time tape or a clean longer capture and rerun with frozen side mapping, time split, matched baseline, placebo, and OOS. No paper/live wiring. | `docs/research_manual/21_persistent_order_execution_v1.md`, `data/research/persistent_order_execution_v1_clean/event_study_report.json` |

## Rejected Or Retired Paths

| Path | Decision | Reason |
|---|---|---|
| Live `intraday_momentum` config override | Blocked | Baseline is strongly negative after costs and churns heavily. |
| Simple cooldown/regime filter promotion | Blocked | Reduces turnover in some windows but does not establish positive OOS edge. |
| Breakout continuation as primary short-cycle alpha | Deprioritized | Current 15m evidence is worse than random baseline after costs. |
| Volatility expansion as primary short-cycle alpha | Deprioritized | Current 15m evidence is net negative after costs. |
| Adaptive ATR trail promotion | Rejected for now | Did not pass robustness gates. Keep only as historical research. |
| Close-confirmed stop promotion | Rejected for now | Did not beat canonical live-like baseline. |
| Intrabar stop-first as an improvement | Rejected for intraday | It worsened churn and net results in the short-cycle diagnosis. |
| Funding/basis carry execution | Research-only | Two-leg costs erase current edge. |

## Promotion Gates

Protection reliability gate:

- Unknown or ambiguous protection never triggers cancel/replace.
- Missing or unverified protection blocks new entry.
- Repair, replace, verification, and failure reasons are recoverable from event logs.
- Summary includes protection counts and status.
- Live tests and compile checks pass.

Intraday research gate:

- Same 15m fixture, universe, fees, slippage, train/test split, random baseline, and minimum event count across candidates.
- Per-trade turnover, fee drag, gross/net PnL, exit reason, MFE/MAE, re-entry gap, direction, session, BTC regime, and volatility context are available.
- Candidate OOS net PnL after costs is positive or at least explicitly better under an approved absolute threshold.
- Drawdown does not worsen beyond threshold.
- Turnover and fee drag fall materially.
- Candidate is not a no-op and has enough events.
- Passing this gate permits bounded paper observation only, not live.

Trend research gate:

- Compare against canonical live-like baseline: daily trend decision plus causal 1h hard-SL execution and MTM drawdown.
- Candidate must improve net PnL and drawdown across frozen windows and universes.
- Entry/regime/universe changes are in scope. Further stop-stage or ATR tuning is not the priority without new evidence.
- Passing the gate permits shadow mode only; bounded paper and live require their subsequent, separate approvals.

Trend entry attribution is research evidence only. It records raw structural candidates before RSI/ATR/price-position/overextension eligibility, labels completed 1/3/5/10-day returns after a 13 bps round-trip cost, and runs fixed 90/30 walk-forward folds. It must not alter live config, signal generation, or shadow behavior.

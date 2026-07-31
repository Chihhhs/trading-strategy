# Trading Strategy Attempts Export

> Export date: 2026-07-31  
> Purpose: provide an LLM with a compact, traceable inventory of strategies and research attempts in this repository.  
> Scope: source strategies, experiment manifests, research artifacts, route logs, paper gates, and current decisions.  
> Safety: this is an evidence index, not an authorization to trade. `execution_authorized` remains false unless the current decision register explicitly says otherwise.

## How to read this file

- `implemented`: a strategy exists in `src/trading_strategy/strategies/` and is registered.
- `research_only`: an implemented or experimental strategy has evidence but is not approved for paper/live.
- `paper_candidate`: a local paper gate was passed; this is not live approval and does not imply current usefulness.
- `rejected`: the tested contract failed a documented gate or was explicitly rejected.
- `measurement_only` / `HOLD`: plumbing or evidence is incomplete; do not infer alpha.
- Results are only comparable when fixture, universe, timeframe, costs, split, and execution model match.

## Executive state

As of the export date, no research family should be treated as a generally validated live alpha. The current live Trend runtime remains the operational baseline, but its canonical live-like baseline gate has not passed. The strongest isolated research result is the 4h cross-sectional momentum shadow candidate, which passed a locked exchange-constrained holdout and is limited to an isolated paper ledger. Several low-capital candidates passed local paper gates, but the current decision register still keeps the broader route program research-only and requires fresh, matched OOS validation. The active new-alpha direction is order absorption followed by persistent order execution; both are incomplete research.

## 1. Registered strategy implementations

| Strategy | Shape | Default TF | Main idea / parameters | Evidence and current decision |
|---|---|---:|---|---|
| `trend` | long/short time-series | 1d | scored trend, BTC filter, RSI/ATR/price-position entry filters, optional derivatives crowding control, dynamic/ATR stop options | Current operational baseline; not promoted by the canonical live-like research gate. RSI ceiling follow-up improved relative windows but had insufficient sample and concentration. |
| `intraday_momentum` | short-horizon fixed TP/SL | 15m | breakout lookback 12, EMA 8/21, volume ratio 1.2, max hold 24 bars | Rejected for paper/live; retain as negative-control wiring baseline. |
| `cross_sectional_strength` | long-only cross-sectional | 1d | 90-day strength, weekly rebalance, top 5; v2 adds positive-breadth filter | v1 and breadth-gated v2 rejected/negative; research-only. |
| `cross_sectional_momentum` | market-neutral cross-sectional portfolio | 4h | 84-bar lookback, 6-bar rebalance, top 3, 7 overlapping cohorts | Passed development/robustness/locked holdout and exchange-rounded replay in one frozen contract; isolated paper shadow only, no live wiring. |
| `trend_pullback_reclaim` | long-only state entry | 4h | 6-bar pullback, 2% drawdown, 84-bar trend, ATR stop | Local low-capital paper gate artifact exists, but route family remains research-only pending current matched OOS/forward evidence. |
| `trend_pullback_fib` | long-only Fib retest | 4h | EMA 120/slope, pivot confirmation, Fib ratio variants, fixed or ATR stop, RR variants | 0.236 + fixed RR looked positive on inspected five-coin fixture, failed on five excluded coins; no robust OOS edge. |
| `short_breakdown` | short-only state entry | 4h | 12-bar breakdown, 84-bar downtrend, funding condition, ATR stop | Local low-capital paper gate artifact exists; no live approval. Route family remains research-only. |
| `neutral_exhaustion_reclaim` | long-only mean-reversion/state entry | 4h | 12-bar pullback, 42-bar neutral trend, 2% drawdown, recovery exit, ATR stop | Local paper gate artifact exists; not a live strategy and not evidence of general robustness. |
| `legacy_unified` | legacy scored strategy / negative control | 1d | fixed TP/SL, intrabar stop-first, price-position and dead-cat filters | Retained for compatibility and negative-control comparisons; not a promotion candidate. |

Source: `src/trading_strategy/strategies/__init__.py`, `src/trading_strategy/strategies/definitions.py`, `.agents/current_decisions.md`.

## 2. Trend family and exit/filter attempts

### 2.1 Core Trend baseline and filters

- Trend core: scored EMA/ADX/ATR/price structure with BTC regime filtering and hard stop logic. This remains the operational baseline, not a validated edge.
- Anti-chase entry filters: RSI bounds, ATR percentage ceiling, price-position bounds, and 60-bar ROC bounds. The fixed 38-coin RSI-ceiling candidate improved three relative windows but was not promotable because the 120d sample was too small and 240d gains were concentrated.
- Derivatives crowding: OI/funding/basis filters and crowding exits were tested as context/risk controls. They are not approved standalone alpha.
- Market context: causal EMA slope, ADX, ATR compression, Bollinger rank, Donchian breakout, volume confirmation, and BTC context. Attribution did not produce a stable cross-fold hypothesis; no shadow/paper promotion.
- Momentum decay time limit: tested as a context/exit component; remains research-only.
- Exit variants: adaptive ATR trailing, close-confirmed stop, breakout-failure exit, and intrabar stop-first. Current decisions reject promotion because robustness or net results did not beat the canonical live-like baseline; intrabar stop-first worsened short-cycle churn/net results.

Sources: `docs/research_manual/02_current_strategy_review.md`, `docs/research_manual/09_trend_market_context_candidate.md`, `docs/research_manual/11_live_trend_38_entry_quality_diagnostic_2026-07-17.md`, `data/research_artifacts/live_trend_entry_rsi_ceiling_50_38_diagnostic.json`.

### 2.2 4h Trend Pullback Fib

- Baseline and 26 one-factor variants were replayed.
- The inspected fixture suggested a positive `Fib 0.236 + fixed RR` combination.
- Unseen-universe replay failed, so the apparent edge is treated as fixture/concentration risk rather than a usable strategy.
- Status: preserve as research evidence; no paper/live wiring.

Sources: `docs/research_manual/22_trend_pullback_fib_4h_2026-07-27.md`, `data/research_artifacts/trend_pullback_fib_optimization_2026-07-27.json`, `data/research_artifacts/trend_pullback_fib_unseen_universe_2026-07-27.json`.

## 3. Short-cycle and intraday attempts

### 3.1 Intraday momentum / breakout

- 15m `intraday_momentum` was evaluated with 4.5 bps fee + 2 bps slippage, short holding periods, and execution diagnostics.
- The baseline was strongly negative after costs and churned heavily.
- Breakout continuation and volatility expansion were both deprioritized as primary short-cycle alpha; current evidence was worse than or negative versus random after costs.
- Cooldown/regime filters reduced turnover in some windows but did not establish positive OOS edge.
- VWAP reversion improved some recent 12/24-bar windows but failed older windows; it remains a research candidate requiring frozen OOS and random-baseline validation.

Source: `docs/research_manual/08_short_cycle_strategy_diagnosis_2026-07-14.md`, `experiments/intraday_momentum_rejected.json`.

### 3.2 S/R Flip and Fibonacci retest

- 1h S/R flip retest was tested with dynamic reference and confidence segmentation.
- Research artifacts include event counts, confidence groups, and dynamic-reference variants.
- Current memory/decision state: fixed OOS Fib results were negative; retracement depth had no meaningful relationship; retest OOS edge was concentrated and unstable.
- Status: research-only, not a usable general strategy.

Sources: `docs/research_manual/23_sr_flip_dynamic_reference_1h.md`, `docs/research_manual/24_sr_flip_confidence_1h.md`, `data/research_artifacts/sr_flip_dynamic_reference_1h.json`, `data/research_artifacts/sr_flip_confidence_1h.json`.

## 4. Cross-sectional and independent-search attempts

### 4.1 Clean-room cross-sectional strength

- v1: daily 90-day strength, weekly rebalance, top 5, long-only with cash filter.
- v2: same contract plus minimum positive fraction 0.5.
- Decision: both rejected; v2 reduced drawdown but remained negative over 300/600 days and its latest window was not clean OOS after diagnosis.

Source: `docs/research_manual/12_clean_room_cross_sectional_strength_2026-07-17.md`, `experiments/clean_room_cross_sectional_strength.json`, `experiments/clean_room_cross_sectional_strength_breadth.json`.

### 4.2 4h cross-sectional momentum

- 14-day momentum portfolio with overlapping cohorts and market-neutral construction.
- Development, normal/stressed robustness, locked holdout, fixed-unit accounting, lot-size/minimum-notional replay were completed.
- Locked exchange-constrained holdout: +16.32% net, 7.43% max drawdown at 1,000 USDC under the documented contract.
- Decision: strongest research candidate, but isolated paper shadow only. Still requires execution reconciliation, point-in-time review, forward evidence, and separate live-safety review.

Sources: `docs/research_manual/13_independent_tradeable_strategy_search_2026-07-17.md`, `docs/research_manual/14_cross_sectional_momentum_shadow_2026-07-17.md`, `data/research_artifacts/cross_sectional_momentum_fixed_unit_replay.json`.

### 4.3 Independent search families

The independent search explored time-series momentum, cross-sectional momentum, funding-aware variants, volatility-scaled variants, mean reversion, and related 4h candidates across long-history and actual-funding fixtures. Some development winners existed, but selection/holdout and robustness were not sufficient to replace the current baseline broadly. Keep the raw artifacts as evidence, not as a candidate list.

Sources: `docs/research_manual/13_independent_tradeable_strategy_search_2026-07-17.md`, `data/research_artifacts/independent_strategy_search.json`, `data/research_artifacts/independent_strategy_search_4h.json`, `data/research_artifacts/independent_strategy_search_4h_actual_funding.json`, `data/research_artifacts/independent_strategy_search_4h_actual_funding_holdout.json`, `data/research_artifacts/independent_strategy_search_long_history.json`.

## 5. Low-capital route inventory (Route 0–44)

The route program is a sequence of hypotheses, not 45 validated strategies. Route numbers are preserved so an LLM can join this export to the route log and artifacts.

| Routes | Attempt | Current interpretation |
|---|---|---|
| 0 | Multi-leg cross-sectional momentum | Early portfolio route; superseded by the isolated 4h cross-sectional momentum shadow contract. |
| 1 | Long-cycle time-series momentum | Tested as a capital-feasibility route; no general promotion. |
| 2 | 1h prior-range breakout | Tested; short-cycle/low-capital evidence did not establish robust edge. |
| 3 | 1h mean reversion | Tested; no validated promotion. |
| 4 | 1h volatility-scaled return momentum | Tested; no validated promotion. |
| 5–6 | 2/4h decision momentum; trend-aligned multi-hour momentum | Tested as multi-hour baselines; research-only. |
| 7–8 | Post-entry trend extension; entry-gated regime momentum | Tested; no stable OOS promotion. |
| 9 | Extreme funding fade | Funding/carry research only; costs and regime sensitivity prevent execution approval. |
| 10 | BTC-relative momentum and reversion | Tested; later residual/excess-momentum work found no consistent improvement. |
| 11 | Funding-gated regime momentum | 128-candidate search had a local winner, but stressed median was weak and the route is not promoted. |
| 12–13 | Asymmetric hourly momentum; fixed-limit multi-hour asymmetric momentum | Tested; no current promotion. |
| 14 | 1h state-only momentum | Tested; cross-venue replay was rejected. |
| 15–19 | Native Hyperliquid 4h state-only, hysteresis, volume confirmation, close-channel, moving-average state | Multiple state variants; some local holdout passes, but no general live approval. |
| 20 | Native 4h trend-pullback reclaim | One of the more promising local route families; still research/paper-bound. |
| 21 | Native 4h short breakdown | Local paper-gate artifact exists; no live approval. |
| 22 | Native 4h volatility expansion breakout | Rejected in holdout. |
| 23 | Native 4h neutral-zone exhaustion reclaim | Local paper-gate artifact exists; no live approval. |
| 24–29 | Daily regime-ranked momentum; 4h volatility-scaled strength; Binance/Hyperliquid replay; breadth state; 4h and 1h cross-sectional grids | Broad search set; preserve as historical evidence, not a selected portfolio. |
| 30 | Native 4h single-position stateful selector | Validated 50-USDC paper baseline; keep unchanged, `execution_authorized=false`. |
| 31 | Native 4h volume/volatility state confirmation | Weaker validated paper baseline; keep unchanged, `execution_authorized=false`. |
| 32 | 4h cross-sectional dispersion state | Research-only; no incremental approval. |
| 33 | 4h path-efficiency confirmation | Research-only; no incremental approval. |
| 34 | 4h multi-horizon momentum agreement | Research-only; no incremental approval. |
| 35 | Causal volume/volatility state classification | No incremental value found. |
| 36 | BTC-residual and cross-sectional excess momentum | No development-consistent improvement; rejected. |
| 37 | Low-capital snowball route | 50-USDC clean-room holdout: +3.97% under 10 bps stress, -18.44% MTM DD, zero skips; 25-USDC sizing failed with -5.66% and 200 skips. Requires matched live-like comparison and new forward boundary. |
| 38–40 | Two-bar leader persistence; higher switch margin; longer trend confirmation | Isolated forward ledgers; known-fixture diagnostics did not beat Route 30; Route 40 breached stress DD. |
| 41–44 | Momentum floor; volatility-normalized ranking; re-entry cooldown and related entry-quality follow-ups | Beat Route 30 on inspected holdout only; not fresh OOS. Must be rerun with Route 30 on a newly fingerprinted boundary. |

Sources: `docs/research_manual/15_low_capital_route_log_2026-07-18.md`, `docs/research_manual/16_low_capital_snowball_route_2026-07-22.md`, `docs/research_manual/18_entry_quality_routes_2026-07-24.md`, `docs/research_manual/19_entry_quality_followup_2026-07-24.md`.

## 6. Funding, derivatives, and carry attempts

- Funding carry and basis compression: tested under conservative and low-cost scenarios; two-leg costs erase the current edge. Research/monitoring only.
- OI + volume + price: treated as a long-unwind proxy, not liquidation evidence. Annual/coin-level results were regime-dependent; fixed BTC rule failed and 4h pretrend was inconclusive.
- Funding-gated momentum and crowding filters: useful as diagnostics or risk context in some routes, but not validated standalone alpha.
- Current decision: do not wire funding/basis/OI as live standalone execution.

Sources: `docs/research_manual/07_carry_funding_basis_backtest.md`, `.agents/current_decisions.md`, `data/research_artifacts/long_unwind*` when present.

## 7. Microstructure and event-driven attempts

### 7.1 Order absorption v1

- Hypothesis: persistent aggressive flow being absorbed may identify a tradable event.
- State: active new-alpha research direction; raw capture and QA are being established.
- Missing: frozen thresholds, complete event study, matched baseline, OOS replay, and execution validation.
- Decision: no paper/live wiring.

### 7.2 Persistent order execution v1

- Hypothesis: persistent execution/order-flow behavior may predict subsequent price movement.
- Mixed capture contained 2,926 trades and 336 collector-error rows from an earlier L2 normalizer bug.
- Clean segment contained 1,244 trades and 12 events but no 15m outcomes.
- Decision: `HOLD`; obtain a complete point-in-time tape or longer clean capture, then rerun with frozen side mapping, matched baseline, placebo, chronological OOS, and cost model.

Sources: `docs/research_manual/20_order_absorption_v1.md`, `docs/research_manual/21_persistent_order_execution_v1.md`, `data/research/order_absorption_v1/`, `data/research/persistent_order_execution_v1_clean/`.

## 8. Non-crypto Hyperliquid news hypothesis

- Separate adapter idea for Hyperliquid equity/oil-style instruments, with event state, news-source policy, profile-specific entry/exit, and point-in-time requirements.
- This is a research design, not a validated crypto strategy and not connected to live execution.

Source: `docs/research_manual/17_non_crypto_hyperliquid_news_strategy_2026-07-24.md`.

## 9. Current rejection / non-promotion rules

Do not treat any of the following as available strategies without new evidence:

- live `intraday_momentum` override;
- simple cooldown-only intraday promotion;
- breakout continuation or volatility expansion as primary short-cycle alpha;
- adaptive ATR trail or close-confirmed stop promotion;
- intrabar stop-first as an intraday improvement;
- standalone funding/basis carry execution;
- any Route 38–44 result selected from the inspected fixture;
- any local paper-gate result as live approval.

The required sequence is: research → cost-adjusted backtest → documented gate → bounded paper observation → explicit live review. The standard cost assumption for comparable crypto tests is 4.5 bps fee + 2 bps slippage, approximately 13 bps round trip for a directional trade.

## 10. Suggested LLM analysis questions

1. Which strategy families have positive after-cost results that survive both temporal OOS and cross-coin/unseen-universe checks?
2. Which apparent winners are concentrated in one coin, one regime, one fixture, or one holdout?
3. What common failure mode explains the Trend, short-cycle, and Route 30–44 results: entry quality, exit giveback, turnover, costs, minimum-notional constraints, or regime dependence?
4. Can the strongest candidates be compared under one identical fixture, universe, timeframe, cost model, capital, and execution model without leakage?
5. What evidence is still missing before order absorption or persistent order execution can be judged as alpha rather than data/plumbing work?

## Source map

- Current authority: `.agents/current_decisions.md`
- Project map: `.agents/project_detail.md`
- Research index: `docs/research_manual/README.md`
- Experiment manifests: `experiments/`
- Machine-readable evidence: `data/research_artifacts/`
- Registered strategy code: `src/trading_strategy/strategies/`
- Route history: `docs/research_manual/15_low_capital_route_log_2026-07-18.md`


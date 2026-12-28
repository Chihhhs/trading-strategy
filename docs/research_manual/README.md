# Research Manual Index

The research manual is the evidence layer for strategy decisions. It records what was tested, under which contract, and what remains allowed. It is not a live configuration surface.

## Reading order

1. [Decision framework](00_decision_framework.md)
2. [Quant research map](01_quant_research_map.md)
3. [Current strategy review](02_current_strategy_review.md)
4. [Research backlog](03_research_backlog.md)
5. [Two research modes and promotion](05_dual_track_execution.md)
6. Read the dated report for the specific candidate or workflow.

For the current permission boundary, read [`../../.agents/current_decisions.md`](../../.agents/current_decisions.md) first. For the active execution queue, read [`../../.agents/improve_plan.md`](../../.agents/improve_plan.md).

## Core framework and planning

| File | Role | Status |
| --- | --- | --- |
| [00_decision_framework](00_decision_framework.md) | Evidence levels and decision rules | Current framework |
| [01_quant_research_map](01_quant_research_map.md) | Research directions and dependencies | Current map |
| [02_current_strategy_review](02_current_strategy_review.md) | Baseline and historical component review | Context; verify against current decisions |
| [03_research_backlog](03_research_backlog.md) | Candidate work queue | Planning context |
| [04_intraday_strategy_candidates](04_intraday_strategy_candidates.md) | Earlier candidate catalogue | Historical context; superseded by 08 for short-cycle status |
| [05_dual_track_execution](05_dual_track_execution.md) | Research modes and promotion boundary | Current workflow |
| [06_alpha_discovery_plan](06_alpha_discovery_plan.md) | Discovery funnel and candidate ranking | Research planning |

## Candidate and execution evidence

| File | Role | Status |
| --- | --- | --- |
| [07_carry_funding_basis_backtest](07_carry_funding_basis_backtest.md) | Carry/funding/basis evidence | Research-only |
| [08_short_cycle_strategy_diagnosis](08_short_cycle_strategy_diagnosis_2026-07-14.md) | Cost-aware short-cycle diagnosis and gate | Current short-cycle gate |
| [09_trend_market_context_candidate](09_trend_market_context_candidate.md) | Trend market-context candidate | Observe/research-only; not a live gate |
| [10_awesome_quant_trading_backtesting_selection](10_awesome_quant_trading_backtesting_selection.md) | External tooling selection | Decision record; not a runtime authority |
| [11_live_trend_38_entry_quality_diagnostic](11_live_trend_38_entry_quality_diagnostic_2026-07-17.md) | Fixed-38 Trend entry diagnostic | Latest Trend evidence; not promotable by itself |
| [12_clean_room_cross_sectional_strength](12_clean_room_cross_sectional_strength_2026-07-17.md) | Clean-room selector evaluation | Rejected; preserve as negative evidence |
| [12_live_trend_rsi_btc_regime_attribution](12_live_trend_rsi_btc_regime_attribution_2026-07-17.md) | Fixed-38 Trend RSI/BTC attribution | Research-only; insufficient promotion evidence |
| [13_independent_tradeable_strategy_search](13_independent_tradeable_strategy_search_2026-07-17.md) | Independent strategy search | Early rejected stage; later shadow result is in 14 |
| [14_cross_sectional_momentum_shadow](14_cross_sectional_momentum_shadow_2026-07-17.md) | Cross-sectional momentum shadow candidate | Bounded paper ledger only; no exchange orders |
| [15_low_capital_route_log](15_low_capital_route_log_2026-07-18.md) | Route history and forward observation contract | Routes 30/31 observation; freeze new variants |
| [16_low_capital_snowball_route](16_low_capital_snowball_route_2026-07-22.md) | Route 37 capital-feasibility baseline | Requires matched-contract comparison before further sizing work |
| [17_non_crypto_hyperliquid_news_strategy](17_non_crypto_hyperliquid_news_strategy_2026-07-24.md) | HIP-3 stock/oil news research line | Separate `new_alpha_research`; paper/research only |
| [18_entry_quality_routes](18_entry_quality_routes_2026-07-24.md) | Entry-continuation routes 38-40 | Forward research-only; no exchange orders |
| [22_route30_capital_formation](22_route30_capital_formation_2026-07-29.md) | Pre-leader capital-formation event study | Measurement-only; cross-venue proxy; no filter promotion |
| [23_liquidation_mean_reversion_event_study](23_liquidation_mean_reversion_event_study.md) | Liquidation-shock reversion protocol | HOLD; not run, no liquidation history |
| [24_leverage_unwind_proxy_event_study](24_leverage_unwind_proxy_event_study.md) | OI/volume/price leverage-unwind proxy study | HOLD; 15 events, one overlapping period |
| [25_leverage_unwind_proxy_review](25_leverage_unwind_proxy_review_2026-07-28.md) | Review of the leverage-unwind proxy result | HOLD; long side only, small and BNB-heavy sample |
| [26_matched_long_unwind_control](26_matched_long_unwind_control_study.md) | Matched-control test and first OOS collection | HOLD; OOS found 0 matched pairs. `price_15m.json` is not kept; re-collect it with `backtest/collect_leverage_unwind_oos.py` |
| [23_route30_preleader_prediction](23_route30_preleader_prediction_2026-07-29.md) | Single-factor future leader prediction | HOLD; no factor qualified for replay |
| [24_route30_design_audit](24_route30_design_audit_2026-07-30.md) | Candidate, target, and proxy observability audit | Design diagnosis; current aggregate inputs cannot identify capital formation |
| [25_route30_timing_study](25_route30_timing_study_2026-07-30.md) | Point-in-time microstructure timing design | HOLD; acquire complete tape before event study |
| [26_route30_timing_study](26_route30_timing_study_2026-07-30.md) | Minimal full-universe leader timing study | Conclusion 3; current 4h/proxy data is insufficient |
| [27_route30_microstructure_data_audit](27_route30_microstructure_data_audit_2026-07-30.md) | Phase 2 trades/OI/mark/index data readiness audit | E; formal timing study blocked by data contract |
| [28_route30_phase2a_aggressor_side_mapping](28_route30_phase2a_aggressor_side_mapping_2026-07-30.md) | Raw side semantics and validation contract | PENDING_VALIDATION |
| [29_route30_phase2a_operational_runbook](29_route30_phase2a_operational_runbook_2026-07-30.md) | Phase 2A collector operations and recovery | Research-only capture |
| [30_route30_phase2a_coverage_audit](30_route30_phase2a_coverage_audit_2026-07-30.md) | Seven-day raw capture audit gate | E; collect before formal timing study |
| [31_route30_phase2a_smoke_test](31_route30_phase2a_smoke_test_2026-07-30.md) | Real Hyperliquid WebSocket runtime smoke test | PASS; seven-day capture allowed, formal study closed |
| [32_route30_phase2b_initial_coverage_audit](32_route30_phase2b_initial_coverage_audit_2026-07-30.md) | Initial seven-day point-in-time capture audit | E; collection in progress, formal study closed |
| [33_route30_phase2b_capture_health](33_route30_phase2b_capture_health_2026-07-30.md) | Operational capture health monitoring | DEGRADED; collection continues, no research statistics |
| [27_route30_microstructure_data_audit](27_route30_microstructure_data_audit_2026-07-30.md) | Phase 2 trades/OI/mark/index data readiness audit | E; formal timing study blocked by data contract |
| [39_btc_two_layer_research](39_btc_two_layer_research_2026-07-31.md) | BTC two-layer regime and setup contract | Research-only protocol; results in the next row |
| [40_btc_two_layer_results](40_btc_two_layer_results_2026-07-31.md) | BTC two-layer replay results | INCONCLUSIVE; no setup passes the evidence bar |
| [40_momentum_failure_attribution](40_momentum_failure_attribution_replay_2026-08-23.md) | Original versus unseen momentum replay | Diagnostic; unseen holdout -29.50%, momentum stays rejected |
| [41_agent_edge_alpha_comparison](41_agent_edge_alpha_comparison_2026-08-24.md) | Comparison with external agent-workflow signals | HOLD; external snapshots are context only |
| [42_edge_alpha_momentum_carry_hybrid](42_edge_alpha_momentum_carry_hybrid_2026-08-25.md) | Momentum plus funding-carry hybrid screen | Research-only; thin holdout +4.93%. The 20-coin fixture is not in Git and must be re-collected |

## Status rules

- A dated report is evidence, not permission.
- A research-only or observe-only result must not be wired into paper/live behavior without the explicit promotion sequence.
- The fixed 38-coin Trend contract is the active research/live-like comparison boundary; older 50-coin results remain historical evidence.
- When a report and the decision register disagree, the decision register wins.

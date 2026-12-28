---
status: active
owner_mode: goal
objective: "Iteratively discover and validate high-alpha trading strategies using intraday signals, on-chain data, event-driven patterns, and ML factors. Target: monthly Sharpe > 2.0 with max drawdown < 15%. Auto-iterate: research -> backtest -> validate -> refine."
updated_at: 2026-08-23T14:54:50+00:00
adapter_id: alpha-discovery
---

# Active Goal State

## Objective

Iteratively discover and validate high-alpha trading strategies using intraday signals, on-chain data, event-driven patterns, and ML factors. Target: monthly Sharpe > 2.0 with max drawdown < 15%. Auto-iterate: research -> backtest -> validate -> refine.

## Authority Sources

- No explicit goal document was provided during bootstrap.

## Operating Contract

- Treat this file as the durable goal state for future agent ticks.
- Treat the authority sources above as the first context to inspect before acting.
- Read current project evidence before choosing the next action.
- Run a bounded progress segment when useful; it does not have to be one tiny step.
- Keep private evidence, credentials, local paths, and raw logs out of public commits.
- End each tick with changed files, validation, residual risk, and the next action.

## Execution Profile

- `cadence=bounded_progress_segment minimum=multi_surface_or_implementation include=coherent_artifact,targeted_validation,state_writeback spend_rule=spend_only_after_artifact_validation_writeback small_streak_threshold=2`
- Repeated small-scale follow-through should expand the next delivery batch or report a blocker before spending quota.

## Non-Goals

- Do not perform irreversible production operations without explicit approval.
- Do not publish private project evidence.
- Do not optimize for activity if no useful artifact or decision can be produced.


## User Todo / Owner Review Reading Queue

## Agent Todo

- [x] [P1] Run `loopx check` against the project registry and record the first project-specific adapter signal or an explicit no-follow-up rationale.
  <!-- loopx:todo todo_id=todo_fa501099a20c status=done task_class=advancement_task action_kind=onboarding_connection_validation completion_continuation=no_followup no_followup=true note=loopx%20check%20passed%20with%20zero%20errors%20and%20one%20unrelated%20projection%20warning evidence=%2Ftmp%2Falpha-loopx-check.log completed_at=2026-08-23T14:54:50%2B00:00 updated_at=2026-08-23T14:54:50%2B00:00 -->
- [x] [P0] Download 5m intraday data for Top-10 crypto (90 days) from Binance
  <!-- loopx:todo todo_id=todo_cace66756c18 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T07:49:03%2B00:00 updated_at=2026-08-23T07:49:03%2B00:00 -->
- [x] [P0] Build intraday momentum + mean-reversion + microstructure signals
  <!-- loopx:todo todo_id=todo_ab2dc74af522 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T07:49:03%2B00:00 updated_at=2026-08-23T07:49:03%2B00:00 -->
- [x] [P0] Implement on-chain alpha: exchange netflow proxy via volume imbalance
  <!-- loopx:todo todo_id=todo_61321e8346c5 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research successor_todo_ids=todo_0233cb6cb749 completion_continuation=successor note=Implemented%20deterministic%20close-position%20volume-imbalance%20netflow%20proxy%20in%20Feature%20Packet%20v3%3B%20research-only%20and%20excluded%20from%20decision%20evidence%20until%20walk-forward%20validation. evidence=docs%2Fcurrent-paper-policy.md completed_at=2026-08-23T09:21:12%2B00:00 updated_at=2026-08-23T09:21:12%2B00:00 -->
- [ ] [P1] ML factor model: LightGBM with 50+ features predicting 4h direction
  <!-- loopx:todo todo_id=todo_29bfe42e8266 status=open task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research updated_at=2026-08-23T07:43:02%2B00:00 -->
- [ ] [P1] Event-driven alpha: detect unusual volume/OI/funding regime shifts
  <!-- loopx:todo todo_id=todo_05c2b20d9fa2 status=open task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research updated_at=2026-08-23T07:43:03%2B00:00 -->
- [ ] [P2] Walk-forward validate all strategies; select top by Sharpe/DD ratio
  <!-- loopx:todo todo_id=todo_f788a9d4809e status=open task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research updated_at=2026-08-23T07:43:04%2B00:00 -->
- [x] [P0] Intraday 5m alpha: ALL NEGATIVE after costs (dead end, confirmed)
  <!-- loopx:todo todo_id=todo_4ae2fa91d079 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T07:49:04%2B00:00 updated_at=2026-08-23T07:49:04%2B00:00 -->
- [x] [P0] Daily momentum breakout: XRP +428% Sharpe 1.53 Win 67% — BEST ALPHA FOUND
  <!-- loopx:todo todo_id=todo_7bfc6b1de8c0 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T07:49:05%2B00:00 updated_at=2026-08-23T07:49:05%2B00:00 -->
- [x] [P1] Social sentiment alpha: Euphoria detector 3/4 EXTREME — contrarian sell zone. SOL/XRP vol z-score >3.3.
  <!-- loopx:todo todo_id=todo_e72bb4c0e3f4 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T08:59:03%2B00:00 updated_at=2026-08-23T08:59:03%2B00:00 -->
- [x] [P1] Meme hunter scan: 604 pairs scanned. TUT +56% score 10.13. UTK accelerating. HL: PUMP +17%.
  <!-- loopx:todo todo_id=todo_5a76568e4576 status=done task_class=advancement_task action_kind=coherent_artifact claimed_by=codex-edge-research completion_continuation=active_goal completed_at=2026-08-23T09:07:55%2B00:00 updated_at=2026-08-23T09:07:55%2B00:00 -->
- [ ] [P0] Walk-forward validate on-chain netflow proxy across 20 assets with timestamp-matched baselines, fees/slippage, sample size and uncertainty.
  <!-- loopx:todo todo_id=todo_0233cb6cb749 status=open task_class=advancement_task action_kind=targeted_validation unblocks_todo_id=todo_61321e8346c5 updated_at=2026-08-23T09:21:12%2B00:00 -->

## Next Action

- [P1] Run `loopx check` against the project registry and record the first project-specific adapter signal or an explicit no-follow-up rationale.

## Recent User Feedback

- Initialized by `loopx bootstrap`.

## Progress Ledger

- Created the initial goal state and registry connection.

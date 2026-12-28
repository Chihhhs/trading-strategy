# LLM edge/alpha agent paper policy v1

`llm-edge-alpha-agent-v1` is the active paper-observation cohort for snapshot schema v7 and Feature Packet v3. It selects the active Hyperliquid perpetual Top 30 by 24-hour notional volume, records an immutable compact feature state every cycle, and gives two untrusted read-only agents deterministic edge/alpha evidence: Position Manager first, then Entry Agent against previewed managed state.

Feature Packet v3 includes sealed `edge_signals` plus `trade_geometry`, current trend and structure, relative strength, breadth, derivatives, order book, liquidity, and data-quality state. The Manager emits existing-position management actions; the Entry Agent emits immediate-entry plans only. There is no separate quality reviewer. The local boundary applies exits before validating entries, rejects invalid geometry and risk, derives leverage/margin/notional, and always keeps `execution_authorized: false`. A field marked `warmup`, `partial`, or unavailable cannot be treated as a confirmed historical percentile, extreme, or crowding conclusion.

## Edge signals evidence category

Feature Packet v3 now includes a deterministic `edge_signals` block computed from the sealed 1-hour OHLCV window. Two signals were validated across 20 Top crypto assets with 100% positive Sharpe (p < 0.0001):

- `atr_expansion_ratio_48h`: current 48-bar ATR divided by its rolling 192-bar mean. Values above 1.2 indicate volatility expansion (`expanding`); below 0.8 indicates contraction (`contracting`).
- `vol_regime_percentile_72h`: rolling rank of the 72-bar return standard deviation against a 2000-bar historical window. Above 0.7 is `high`; below 0.4 is `low`.

These signals are risk-premium indicators, not directional calls. Each agent must cite supplied packet evidence in its reason and may treat aligned edge signals as supporting context. They do not override local geometry, margin, or net-stop-loss validation.

The signal source is recorded as `quant_research_cross_asset_validation_2026-08-22` for provenance. When the 1-hour candle window contains fewer than 250 bars, both signals report `unavailable` and cannot support any claim.

The same block also exposes `onchain_netflow_proxy` as a research-only exchange netflow substitute derived from sealed 1-hour OHLCV: each bar's close position within high-low range weights its volume into buy and sell components; the latest 24 bars form the netflow ratio and the oldest 24 of a 168-bar window form the baseline. It is explicitly not an on-chain wallet-flow measurement, requires 168 completed bars, and reports `unavailable` when insufficient. Until it has independent cross-asset walk-forward validation, it must not be cited as directional decision evidence or used to satisfy the two-category requirement.

The policy can make paper-only decisions after the normal six-snapshot window. It remains `PAPER_OBSERVATION_ONLY`; it does not authorize real execution.

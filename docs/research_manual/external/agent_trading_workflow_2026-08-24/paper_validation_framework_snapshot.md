# Paper lifecycle and expectancy validation

## Boundary

This framework is read-only. It evaluates append-only paper audits and never changes `execution_authorized: false`, paper state, strategy configuration, or exchange behavior.

## 1. Lifecycle gate

`evaluate-paper-validation --audit <audit.jsonl>` reconstructs entries and exits from the audit ledger. It fails on malformed events, an exit without a matching entry, duplicate open entries, or any record claiming authorized execution. A lifecycle is `PASS` only after at least one paper entry has a matching paper exit and no position remains open. It is not a profitability result.

## 2. Expectancy gate

Every Entry Agent plan is schema v2. The cycle-sealed strategy identity is copied to the paper-entry audit event.

Create an immutable manifest before inspecting paper outcomes:

```json
{
  "schema_version": 2,
  "strategy_id": "example-v1",
  "hypothesis_id": "H-EXAMPLE-001",
  "strategy_fingerprint": "replace-with-the-current-agent-manifest-fingerprint",
  "oos_start": "2026-09-01T00:00:00Z",
  "min_closed_trades": 20,
  "min_oos_closed_trades": 20,
  "max_drawdown_fraction": -0.25,
  "costs": {"fee_bps_per_side": 4.5, "slippage_bps_per_fill": 2.0},
  "promotion_gates": {"min_profit_factor": 1.2, "min_distinct_symbols": 3, "min_distinct_months": 3, "max_symbol_trade_fraction": 0.5, "max_month_trade_fraction": 0.5}
}
```

Run:

```text
evaluate-paper-validation --audit data/paper/audit.jsonl --expectancy-manifest research/expectancy-manifest.json --output research/expectancy-report.json
```

The report includes post-cost PnL, expectancy per trade and R, win rate, profit factor, cash drawdown, and a deterministic 2,000-resample bootstrap confidence interval of mean PnL. It evaluates only exits at or after the predeclared `oos_start`.

`FAIL` means ledger or contract integrity failed. `HOLD` means insufficient sample, non-positive OOS expectancy, confidence interval not above zero, PF below 1.2, drawdown breach, or month/symbol concentration. A schema-v2 or current schema-v3 manifest makes those promotion checks executable. `KEEP-RESEARCH` requires every stated gate but remains research-only; it never enables real trading.

## Contract

The manifest must define the strategy identity, fingerprint, OOS start, sample thresholds, costs, drawdown limit, and concentration gates. This framework measures the forward paper realization of that contract; it does not invent a signal or make an LLM rationale into evidence.

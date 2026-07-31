# Route30 research design failure diagnosis

Date: 2026-07-30

Decision: `design_audit_only`; no indicator, filter, model, parameter search, paper/live, or execution authorization change.

## Candidate and target timeline

Candidates: 7038; positives: 157; negatives: 6881; Initial Failures: 15; matched pairs: 63.

Candidate is selected at decision close t when 12-bar rank is greater than five and the coin is not the current Route30 target. Top-5/top-1 labels use future 12-bar rank; Route30 entry is a causal target change executed at the next bar open. The upstream per-coin cooldown remains part of the selection contract.

## Baselines

The artifact reports fixed current-rank-only, momentum-only, and current-rank-plus-momentum strata for discovery, confirmation, and diagnostic OOS. No model or composite score is fitted.

## Event geometry

Each positive event has a -12 to +6 bar window. The ledger records rank, one-bar rank change, residual return, volume ratio, volatility, OI change, funding percentile, BTC regime, breadth, and Route30 target status. Onset is defined by fixed diagnostic boundaries: first one-bar rank decrease, residual return turns positive, volume >=1.5x, abs(OI change) >=5%, funding percentile outside 25-75%, volatility >=2%, and Route30 target. These boundaries describe geometry only; they are not proposed filters.

The positive/control onset distributions are in `route30_design_audit.json`; they are distributions, not a signal definition.

## Mechanism identifiability

- persistent_buy_pressure: `partial`, events=47. OHLCV plus proxy OI/funding can describe persistence, not aggressor identity.
- short_covering: `partial`, events=26. Price up plus OI down is a proxy; liquidation and side data are absent.
- sector_rotation: `unavailable`, events=0. No explicit sector map or sector-level flow is present.
- liquidity_migration: `partial`, events=0. Aggregate volume cannot identify venue-level flow migration or aggressor direction.
- volatility_expansion: `partial`, events=68. Range/realized volatility are observable, but the initiating mechanism is not.
- unclassified_events: 51; labels are non-exclusive and no event is forced into a mechanism.

## Decision and next experiment

No factor or mechanism is promoted. The single next experiment is a fresh point-in-time Hyperliquid trades/L2/liquidation/venue-OI capture followed by the same event-geometry and matched-control audit. If it shows no stable pre-rank timing difference, stop and record that aggregate OHLCV/OI/Funding cannot identify capital formation for Route30.

Final answer: the current result is a design-observability failure, not proof that no early signal exists; aggregate OHLCV/OI/Funding cannot yet distinguish capital formation from selection-conditioned price continuation.

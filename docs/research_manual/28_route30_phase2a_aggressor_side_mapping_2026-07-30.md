# Phase 2A Aggressor-Side Mapping

Status: `PENDING_VALIDATION`

The collector preserves Hyperliquid's raw `side` field and sets
`aggressor_side_validated=false`. It does not calculate formal signed flow.

The official Hyperliquid [notation](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/notation)
documents trade side as:

- `B` = Bid = Buy
- `A` = Ask = Short

The documentation also describes this side as the aggressing side for trades.
The raw field and original payload remain the source of truth; the normalized
signed-flow field stays disabled until the following local validation is
completed:

1. Verify the documentation version and capture it in the manifest.
2. Preserve a small raw sample containing both `B` and `A` records, including
   exchange trade ID, timestamp, price, size, and payload hash.
3. Manually review the sample against the documented side semantics.
4. Run deterministic tests that assert only the frozen mapping:
   `B -> +1`, `A -> -1`, unknown/null -> `null`.
5. Record the signed-volume convention: `signed_volume = quantity * sign`,
   positive for the documented buy/aggressing-B side and negative for the
   documented sell/aggressing-A side.

Until this report changes from `PENDING_VALIDATION`, no derived signed flow,
CVD, imbalance, or timing event may use the mapping.

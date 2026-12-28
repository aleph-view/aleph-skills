---
name: defi-lending-risk
description: Stress one collateral asset against a different debt asset over seven
  days of hourly reference prices. Derive the opening health factor needed to stay
  above one and the debt repayment or collateral addition that would restore opening
  coverage at the weakest mark.
metadata:
  id: skill:defi-lending-risk
  version: 1.1.0
  category: DeFi Protocols
---

# DeFi Lending Risk

## 1. Definition

### Core Capability and Objective

What starting health factor would have kept a hypothetical loan strictly above one at every sampled hour? At the weakest mark, how much of the original debt would an external repayment have to remove to restore opening coverage? Compare that with adding collateral while leaving debt unchanged.

### Applicability and Scope

Use for a single positive collateral balance and a single positive debt balance in different assets. Hold both unit balances and the positive liquidation threshold fixed until the modeled adjustment. Treat each USD price series as an external reference. Use relative returns and drawdowns for investment performance and portfolio risk analysis for wallet holdings.

### Research Subject

Assign one verified coin ID to collateral and another to debt. Resolve the two roles explicitly. A token symbol alone may be ambiguous. Keep wrappers and underlying assets separate. A reference pair provides no evidence that any venue offers this loan.

### Input Parameters

Select a closing UTC hour and the mark exactly 168 hours earlier, both inclusive. Default to the latest completed UTC hour for which both histories are available. State any lag. Honor an explicit cutoff and leave gaps visible. Confirm the two coin IDs before retrieval. No starting health factor, liquidation threshold value or loan quantity is required. Report the smallest qualifying starting factor on a six-decimal grid by default. A user can specify zero to twelve decimal places.

### Capability Limits

The result covers hourly observations only. Intra-hour prices, venue oracles, account balances, interest, liquidation rules, market capacity, fees and execution are outside the model. A historical boundary cannot establish actual liquidation, a safe future borrowing level or an individual repayment recommendation.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Retrieve one USD price history per role | id, vs_currency=usd, from, to | One USD mark per coin and timestamp |

Use `search_datasets` and `load_resource` with the `data:` prefix. Check access and cost before each new read. Reuse matching saved results first. For an approved new `query_data` request use `method="rest"`, `presentation="saved"` and a fresh request UUID. Request each exact coin ID with the same inclusive range in Unix seconds. An extra leading hour can cover an omitted endpoint. Read the full documents with `read_result` and follow any remaining cursors.

Check the request IDs, saved parameters and full chart ranges. In `result.prices` identify each UTC hour by `timestamp_ms` and use its positive `price`. Convert milliseconds to seconds before joining. Record excluded marks outside the chosen window. Reject duplicate, off-hour or conflicting observations. Never substitute a previous price or infer an unobserved quote from market capitalization.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Paired prices | result.prices[].price for collateral C and debt D at the same timestamp_ms | USD per unit |
| Derived | Health multiplier | M(t) = (C(t) / C(0)) / (D(t) / D(0)) | Multiple of starting health under fixed units and threshold |
| Derived | Starting factor boundary | m = minimum M(t), including the opening. Require opening health factor strictly greater than 1 / m | Dimensionless exclusive lower bound |
| Derived | Debt repayment | 100 × (1 − m) | Percent of the original debt units repaid from outside the collateral |
| Derived | Collateral addition | 100 × (1 / m − 1) | Percent of original collateral units added with debt unchanged |

> **Note** Health factor equals liquidation threshold times collateral value divided by debt value. The fixed threshold and quantities cancel in the ratio to opening health. The opening mark makes m at most one. With 169 matched marks there are 168 hourly intervals. Any missing or null mark suppresses the stress result. Exact ties retain every weakest hour.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:defi-lending-risk/scripts/analyze.py` | Match the two price histories, verify all intervals and solve the strict factor boundary and the two separate restoration scenarios. |

> **Note** For `run_python` use the Script ID as `script_path`, the saved collateral chart ID as `result_id` and `presentation="saved"`. Pass `--debt DEBT_RESULT_ID --collateral-id COLLATERAL_COIN --debt-id DEBT_COIN --start START --end END` as separate strings in `args`. Add `--places N` to change the grid. Read JSON from `result.stdout`. For local replay keep both original files together and run `aleph skill run defi-lending-risk analyze.py COLLATERAL_FILE` with the same arguments.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Boundary | What opening coverage would have survived every sampled mark above one? | Multiply starting health by m. Solve for the starting value that would give a minimum of one | Equality fails the strict test. The bound is an infimum. On a decimal grid, move to the first grid point strictly above it |
| Restore coverage | How much would restore opening health at the weakest mark? | For repayment fraction r solve m / (1 − r) = 1. Separately solve m × (1 + a) = 1 for an added collateral fraction a | Report the two unit denominators separately. Either adjustment alone restores the starting ratio under fixed prices. The model assumes it remains possible to adjust |
| Sensitivity | Does the direction of borrowing matter? | Exchange the primary and secondary receipts and both coin IDs. Keep the same hours and recompute the minimum | The reversed path takes the reciprocal at every mark. Its minimum depends on the original maximum. The weakest time can move |

## 4. Result Delivery

**Result.** Give the roles, weakest hour or tied hours, multiplier, strict opening boundary and smallest factor at the stated precision. State the separate repayment and collateral percentages. With incomplete coverage give the missing marks and withhold the boundary.

**Rationale.** Cite both saved IDs, coin IDs, UTC endpoints, collection times, excluded marks, matched intervals and opening and weakest prices. Show both restoration equations. Describe the fixed-unit and threshold assumptions, and keep actual account health, available liquidity and liquidation outcomes unknown.

---
name: market-capital-flows
description: Measure stablecoin market share against global crypto capitalization,
  compare circulating supply over time and assess whether these liquidity indicators
  support a claim of net capital inflow.
metadata:
  id: skill:market-capital-flows
  version: 2.1.0
  category: Market Analysis
---

# Market Capital Flows

## 1. Definition

### Core Capability and Objective

How large is the stablecoin category relative to the market, and what can that share tell us about capital flows? Separate changes in valuation from changes in outstanding token units.

### Applicability and Scope

For a market snapshot, pair one stablecoin category with the global USD total. For a trend, compare independently paired snapshots of that same category. For growth in a particular stablecoin, measure units separately using dated supply records.

### Research Subject

Use a unique category ID and its source time. The global observation supplies the denominator. Identify each supply series by coin ID and UTC timestamp. A single coin cannot stand in for a category.

### Input Parameters

Use `--stable-category stablecoins` by default or `usd-stablecoin` for the USD subset. The default `--max-skew-min 10` allows a ten-minute gap between source updates for a near-time estimate. Use zero for exact alignment or the user's specified tolerance. Do not widen the window to obtain a result.

Supply analysis uses all returned observations per coin by default. Set `--last N` to select the latest positive number of daily observations before checking values. Use disjoint intervals, with one row per UTC day.

### Capability Limits

One pair measures a share at approximately one time. Prices, category membership and the global denominator can all change it. Neither a valuation change nor a supply increase proves a net cash inflow. Confirming a flow requires dated receipts for money entering and leaving the same defined population over the same interval.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.categories.markets` | Coins Categories List with Market Data | Selected category in result.categories | Use a category board that includes the requested ID | One category update |
| `market.global.market` | Crypto Global Market Data | Optional denominator in result.market | No required parameters | One global update |
| `market.coin_charts.circulating_supply_range` | Circulating Supply Chart within Time Range by ID | Optional result.supply when entitled | Verified coin id, from and to | One supply observation |

Use `search_datasets` and `load_resource` with the `data:` prefix to check contracts, access and cost. Reuse compatible saved results. For new authorized reads use `query_data` with method `rest` and presentation `saved`. Inspect full documents with `read_result`. Preserve the original request and its view. Receipt defaults can include unused options. A category absent from a limited board has unknown value.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Category value | categories[].market_cap for the exact id, with updated_at | USD at an ISO time |
| Native | Global value | market[].total_market_cap.usd with updated_at | USD at Unix seconds |
| Derived | Stablecoin share | 100 × category value / global value | Percent of global capitalization |
| Derived | Update gap | Absolute difference between source times in UTC | Seconds, checked before division |
| Derived | Supply change | Last supply minus first supply, then 100 × change / first supply | Coin units and period percent at supply[].timestamp_ms |

> **Note** Compare source times separately from retrieval times. Withhold the share if either update is absent, the gap exceeds tolerance, the denominator is nonpositive or the category exceeds the global total. Never add overlapping categories. Keep missing supply values unknown and suppress growth rates from a zero base.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:market-capital-flows/scripts/analyze.py` | Pair category and global valuations and measure separate changes in circulating units. |

> **Note** Pass this ID as `script_path` to `run_python` with the saved category `result_id` and args `["--add","<global result ID>"]`. Repeat `--add ID` for separate supply receipts or use a supply receipt alone. Locally run `aleph skill run market-capital-flows analyze.py results/<category_id>.json --add <global_id>` with the actual saved result IDs and both files in the same directory.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Market share | How large is the stablecoin sector? | Compare one category with global USD capitalization within the time tolerance | Give both source times. A broad category can include non-USD pegs. |
| Share change | Has stablecoin dominance risen? | Compare the same category across two separately valid pairs and report the change in percentage points | A falling global denominator can lift share even when stablecoin value is unchanged. Check category membership. |
| Balance change | Is more of a named asset circulating? | Compare matching supply endpoints in token units. Verify requested dates, actual elapsed time, missing days and revisions | A change in classification can move the reported float. This measurement cannot establish redemptions or deposits. |

When a question concerns net inflows, state which flow records would distinguish cash movement from revaluation. Do not use trading volume, the change in market cap or the change in circulating supply as a cash-flow estimate.

## 4. Result Delivery

**Result.** Give the selected population, timestamps, numerator, denominator, percentage and time gap. Report any change in supply separately and state whether the cash-flow question remains open.

**Rationale.** Preserve receipt IDs, board view, update tolerance, interval coverage and omitted values. Explain how the choice of category or denominator could change the finding.

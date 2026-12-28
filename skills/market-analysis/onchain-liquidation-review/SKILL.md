---
name: onchain-liquidation-review
description: Review one documented backstop liquidation from a public protocol strategy.
  Compare the transferred quantity with later close activity and value the transferred
  units at two neighboring hourly USD spot marks.
metadata:
  id: skill:onchain-liquidation-review
  version: 1.1.0
  category: Market Analysis
---

# Backstop Liquidation Review

## 1. Definition

### Core Capability and Objective

How much exposure did a liquidation strategy take over? How large were its subsequent ordinary closing trades, and how did the USD reference value of the transferred units change across the surrounding hour?

### Applicability and Scope

Review one observed backstop transfer on a default Hyperliquid perpetual. Require an approved anonymous summary of the public protocol strategy's activity. A market risk indicator, ordinary trade, predicted liquidation level or news report cannot establish a forced transfer.

### Research Subject

One non-personal protocol vault strategy and one unprefixed perpetual instrument. Identify its native coin, exact symbol and underlying asset ID. Verify the strategy against the official protocol vault hierarchy. The strategy is the receiving counterparty. Exclude personal accounts, depositors and account balances.

### Input Parameters

Select the instrument, UTC cutoff and follow-up period. Use the first 60 seconds after the transfer for an immediate response check unless the user specifies another period from 1 to 3600 seconds. Require an observed page covering the requested time selection. Clarify ambiguous instrument mappings and the event of interest before gathering evidence.

### Capability Limits

One observed strategy episode cannot establish market-wide liquidations, victim counts, the fate of a specific lot or profit. The activity source retains a bounded history. Page size alone cannot establish completeness. Keep the native quoted amounts separate from USD spot valuations. The reported target, collateral, oracle denomination and payment currency can differ.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | External USD prices at two consecutive UTC hours | id, vs_currency, from, to | Asset and observation time |
| `market.derivatives.exchange_details` | Derivatives Exchange Data by ID | Match one default perpetual to its underlying coin | id, include_tickers | Venue with selected tickers |

Use `search_datasets` and `load_resource` with the `data:` prefix and prefer existing matching results. For each approved new REST read check the cost, then use `query_data` with a fresh request UUID and saved presentation. Stop on denial or unbounded cost. Read all pages with `read_result`. Select `hyperliquid` and `unexpired` tickers. Select USD history for the underlying using Unix seconds spanning both hourly points. Check the actual granularity before continuing. The ticker snapshot verifies the instrument only.

Review an authorized public Info fill history separately. Verify the protocol parent, strategy name and role. Require a bounded `userFillsByTime` selection with aggregation disabled. Keep only a single known instrument and a single strategy. Check the source cap before filtering. Deduplicate by native coin, execution time, trade ID and side. Stop on conflicts. Do not include transaction identifiers, wallet addresses or counterparties in the summary.

Confirm an explicit `backstop` liquidation marker and that the strategy is the receiving side. Require the affected direction in the liquidation label and agreement with receipt of a long by purchase or a short by sale. Exclude direct market liquidations. Accept later rows only when they lack a liquidation marker and explicitly close the same direction by the opposite trade side. Reject any intervening activity that breaks this sequence. Keep subsequent closes outside the forced transfer count.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Underlying | tickers.symbol, base, coin_id, contract_type, target and expired_at | Unique perpetual and reported market target |
| Native | Hourly price | prices.timestamp_ms and price | USD per unit, at the enclosing UTC hour and the next hour |
| Derived | Group value | Sum of execution price times base quantity for each time and class | Native quote units. Keep positive price and size precision |
| Derived | Closing activity | 100 times observed close quantity divided by transferred quantity | Percent. A match in size cannot establish inventory attribution |
| Derived | Quoted price change | 10000 times the ratio of closing VWAP to transfer price minus 10000 | Basis points of the observed price move. Never sign as account profit |
| Derived | Spot marks | Transferred units times each of the two hourly spot prices | USD at each reference time. The later mark is retrospective |

> **Note** A later USD reference cannot price an earlier execution precisely. Missing hourly marks, invalid quote units or an unclear liquidation role preclude a result. No observed close leaves its average price unknown.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:onchain-liquidation-review/scripts/analyze.py` | Validate an anonymous transfer episode, compare close activity and calculate separate spot valuations. |

> **Note** Use `run_python` with the script path, saved presentation and the chart as `result_id`. Pass `--venue RESULT_ID --episode SUMMARY_JSON --as-of UTC_TIMESTAMP` and optionally `--follow-seconds N`. For CLI use the chart file first and retain both original filenames together. Read JSON from `result.stdout`.

Supply one summary object with `venue` set to `hyperliquid`, exact `symbol`, native `coin`, underlying `asset`, inclusive `start_ms`, exclusive `end_ms`, zoned observation time `received`, unique record count `rows`, `capped` set to false, `role` set to `protocol_counterparty` and `groups`. Use a selection of at most seven days. Add one millisecond to an inclusive final source timestamp. Preserve the original review privately.

Group verified observations by millisecond in increasing order. Each group is an array of timestamp, action, integer count, summed base size and summed native quote value. Use positive decimal strings for the final two fields. Start with exactly one `backstop_long` or `backstop_short` and use the corresponding `close_long` or `close_short` thereafter. The script checks consistency. Authentication and removal of duplicate source records belong to the preceding review.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Classify | Was this a forced transfer? | Compare the source marker, role, trade side and explicitly labeled direction | Count only the backstop leg. Separate all later ordinary executions |
| Reconcile | How large were subsequent closes? | Compare observed size and average price within the specified interval. Repeat for a shorter limit if timing matters | Equal quantities can arise from unrelated inventory. Fees and margin changes remain unknown |
| Revalue | How large was the exposure in USD? | Apply both independent spot observations to the same quantity | Report the timestamps and both valuations. A difference reflects changing spot marks only |

## 4. Result Delivery

**Result.** State the instrument, observed direction, transferred amount, closing volume and price change over the requested horizon. Report the two USD reference values separately. A censored history cannot establish the absence of other events.

**Rationale.** Cite the two receipt IDs, source selection and clocks, event classification, aggregation checks, exclusions, price units and time limits. Leave ownership, account profitability, causal effects and market totals unknown.

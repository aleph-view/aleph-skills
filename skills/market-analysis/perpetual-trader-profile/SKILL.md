---
name: perpetual-trader-profile
description: Identify which perpetual markets dominate an authorized strategy's observed
  turnover. Compare its share in each market with the venue's rolling turnover mix
  across the same basket.
metadata:
  id: skill:perpetual-trader-profile
  version: 1.1.0
  category: Market Analysis
---

# Perpetual Trader Profile

## 1. Definition

### Core Capability and Objective

Measure how concentrated one strategy's trading was across selected perpetual contracts. Compare instrument shares with the same basket at the venue and identify the largest differences in percentage points.

### Applicability and Scope

Which instrument led the observed turnover? How did the mix compare with the venue's 24-hour activity? Does the conclusion persist when the basket changes?

### Research Subject

Use an authorized anonymous sample for one strategy, venue and default perpetual market universe. Confirm the selected strategy and its scope locally. For a public protocol strategy confirm the parent lists the exact child and the child reports the expected role. Never select arbitrary traders or include depositors, peers or unrelated accounts.

### Input Parameters

Agree on two to eight native contracts, a UTC window of at most seven days and an evidence cutoff. Use one day when no duration is specified. Choose the basket before comparing shares. Require the same quote basis, unit contract multiplier and linear pricing across the strategy's instruments. Verify that size represents base units and price represents quote units per base unit. A ticker suffix or fee currency cannot settle these questions on its own.

### Capability Limits

The profile covers the returned sample and the named basket only. The query may be capped or restricted to recent records. Even an uncapped page cannot prove a complete period. This comparison gives no strategy profits, risk-adjusted returns, cash flows or share of venue trading. A venue snapshot can overlap the strategy's trades or follow them.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.exchange_details` | Derivatives Exchange Data by ID | Perpetual identity, target, last trade time and converted 24-hour turnover | id, include_tickers | One exchange and its ticker rows |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse a matching receipt. Verify permission and price before a new `query_data` REST read with the venue ID, `include_tickers` set to `unexpired`, a fresh request ID and saved presentation. Inspect the original selection and complete result with `read_result`. Stop on denial, unknown cost or an ambiguous contract.

Separately require an authorized execution export or a verified aggregate derived locally from one. Keep all account details and raw activity outside the script. Require one unaggregated page with a 2,000-record source limit. For a half-open millisecond window use an inclusive source end one millisecond before the requested end. Validate positive finite price and size, native market, time, side and trade ID. Identify each fill by native instrument, execution millisecond, trade ID and side. Reject conflicting or repeated keys. Preserve distinct fills sharing a timestamp. Keep only the chosen default perpetual contracts in the basket. Exclude spot, inverse, scaled and prefixed instruments. Count all other observations separately.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Contract key | params.id, exchanges.name, symbol, base, coin_id, target, target_coin_id, contract_type and expired_at | Exact venue, native base and unexpired perpetual |
| Native | Venue benchmark | converted_volume.usd and last_traded | Reported rolling USD volume and Unix seconds |
| Derived | Strategy turnover | Sum positive size × price across both buy and sell fills of each selected market | Native quote units, gross of fees |
| Derived | Shares | Divide a market's amount by its own basket total and multiply by 100 | Compute the strategy and venue percentages separately |
| Derived | Difference | Strategy share minus venue share | Percentage points |
| Derived | Concentration | Sum squared percentage shares before rounding | Herfindahl index from zero to 10,000. Higher values indicate greater concentration |

> **Note** Match each native code to a unique base-USD symbol, coin ID and reported target. Require one common ticker time within five minutes before the venue receipt. The receipt must be within one day of both basket endpoints. Compare percentages only. Keep the strategy's quote units separate from converted USD and avoid any stablecoin parity assumption.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:perpetual-trader-profile/scripts/analyze.py` | Validate anonymous basket totals and compute market shares, tied leaders and concentration against the saved venue sample. |

> **Note** Use `run_python` with the script ID as script_path and saved venue ID as result_id. Supply `--sample JSON --as-of ISO_TIMESTAMP` in args, with the compact aggregate as one string. For the CLI place the receipt path before those arguments. Check the exit status and read JSON from stdout. Ticker indexes are zero-based.

Build the aggregate locally with exactly these fields.

- Set `exchange` and `name` to the venue ID and exact name. Set `target` and `target_coin` to the shared target code and coin ID. Verify these identities against the exchange receipt and contract terms.
- Set `received` to the execution page retrieval time with timezone. Use integer UTC milliseconds in `start_ms` and `end_ms` for the requested half-open window. Supply minimum and maximum times for all observations as `first_ms` and `last_ms` and for the basket as `basket_first_ms` and `basket_last_ms`.
- Set `returned` and `distinct` to the page and unique fill counts. They must agree. Set `at_limit` to true at 2,000 rows and false otherwise. Include the total distinct instrument count in `instruments` and the nonbasket fill count in `outside`.
- In `markets` provide one object per selected contract. Include `native` for the native base code, `coin` for the base coin ID, `symbol` for the exact venue symbol, `count` for the number of fills and `turnover` for their summed size times price as an ordinary decimal string. Multiply and sum in decimal arithmetic before rounding. Every selected instrument needs at least one fill and positive reported venue turnover.

The script checks identities, counts, time bounds and arithmetic. The analyst must confirm permission, units and source uniqueness before aggregation. Never pass addresses, execution IDs, orders, individual fills or participant information.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Dominance | Which contracts lead? | Compare basket turnover shares and preserve ties | A large share can come from a few large fills |
| Venue mix | How different is the composition? | Compare the same contracts, share differences and concentration indexes | An overlapping or later venue read gives descriptive context only |
| Basket sensitivity | Does one market explain the result? | Recompute the entire aggregate and venue denominator for an agreed smaller basket | A changed ranking can reflect selection. Never fill a missing market with zero |

## 4. Result Delivery

**Result.** Give basket leaders, market shares, differences and concentration. Report matched and excluded counts, observed span, any cap and the effect of alternative baskets. Label the population and its limits.

**Rationale.** Cite the venue receipt, ticker indexes, time basis and approved anonymous source. Show both denominators with their respective units. State whether the venue observation preceded, overlapped or followed the observed executions. Keep any private source audit separate.

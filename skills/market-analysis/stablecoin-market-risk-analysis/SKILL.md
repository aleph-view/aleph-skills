---
name: stablecoin-market-risk-analysis
description: Compare spot and 24-hour peg deviations, circulating balances and market
  cap concentration for selected stablecoins with documented fixed USD targets. Measure
  supply changes between dated snapshots.
metadata:
  id: skill:stablecoin-market-risk-analysis
  version: 1.0.0
  category: Market Analysis
---

# Stablecoin Market & Risk Analysis

## 1. Definition

### Core Capability and Objective

Which selected stablecoins trade furthest from their targets, and how much circulating supply is associated with those observations? Distinguish a price gap from a change in circulation.

### Applicability and Scope

Use for “Which of USDC and USDT is further below its target?” or “Did reported circulation shrink between two comparable observations while the closing gap widened?” A comparison of circulation requires two independently dated pages. For a daily series, verify every requested cutoff and disclose any gaps.

### Research Subject

Use one exact market coin ID and one documented, fixed USD target per asset, held constant over each observation and its prior 24 hours. A ticker alone cannot verify either identity or peg. Exclude changing references, yield-bearing wrappers and assets linked to another currency unless their fixed USD target is independently established for the full period.

### Input Parameters

Repeat `--reference-usd ID VALUE` for each confirmed target. State the source or assumption behind each reference. For a one-dollar benchmark on USDC and USDT, use `--reference-usd usd-coin 1 --reference-usd tether 1`. Use `--band-bps B` only when a tolerance is specified. Without a band the script leaves breach flags unset.

Use one saved USD market page per snapshot. Pass `--previous ID` for an earlier comparable page. Cross-asset rankings allow up to ten minutes between source updates by default. Set `--max-skew-min 0` for identical timestamps or specify the user's tolerance.

### Capability Limits

Rolling highs and lows do not reveal the event times or duration of a deviation. A single page cannot establish a supply contraction. Changes in float can reflect reclassification. A market quote establishes neither redemption terms, reserve adequacy nor solvency. An observed price gap alone cannot establish a lasting depeg.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Spot price, rolling extremes, circulating units, valuation and source time in result.coins | vs_currency=usd, selected ids, page and per_page | One listed coin per page at its last update |

Find the contract with `search_datasets` and inspect the `data:` resource, cost and access with `load_resource`. Reuse a matching page first. For authorized new reads call `query_data` with method `rest`, presentation `saved` and parameters such as `{"ids":"usd-coin,tether","vs_currency":"usd","page":1,"per_page":2}`. Read the full document with `read_result`. Preserve the original query. Defaults in a saved receipt can differ from the request. Match the exact returned IDs and never assume an absent row has zero supply.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Spot and extremes | coins[].current_price, low_24h and high_24h | USD per token at last_updated and over the reported rolling 24 hours |
| Native | Stocks | coins[].circulating_supply and market_cap | Token units and reported USD value |
| Derived | Signed deviation | 10,000 × (price − target) / target | Basis points, negative below the target |
| Derived | Largest rolling gap | Greater of the absolute deviations at low_24h and high_24h | Basis points, requiring both extremes and a consistent range |
| Derived | Supply change | Later minus earlier circulating units, then 100 × change / earlier units | Tokens and period percent for one matching ID |
| Derived | Panel concentration | Share = market cap / sum of selected market caps. HHI = sum of squared fractional shares | Percent shares and a 0–1 index for the complete selected panel only |

> **Note** A spot breach requires an absolute deviation strictly above the chosen band. Missing quotes stay unknown. A zero starting quantity leaves the percentage change undefined. Report all source updates and separate missing, inconsistent and stale observations.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:stablecoin-market-risk-analysis/scripts/analyze.py` | Compare fixed-target deviations, rolling extremes, panel concentration and optional changes in reported float. |

> **Note** Pass this script ID as `script_path` to `run_python` with a saved `result_id` and args `["--reference-usd","usd-coin","1","--reference-usd","tether","1"]` for the one-dollar comparison. Locally run `aleph skill run stablecoin-market-risk-analysis analyze.py results/<result_id>.json --reference-usd usd-coin 1 --reference-usd tether 1` with the actual ID. Keep both saved files in the same folder when using `--previous`. Decimal values are strings.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Peg stress | Which quotes need review? | Compare signed spot gaps and the largest absolute rolling deviation against the same target per coin | Rank valid rows only. Report ties and omitted IDs. Withhold cross-asset rankings when the update gap exceeds tolerance. |
| Supply pressure | Did float shrink while the deviation widened? | Match coin IDs at ordered endpoints. Compare unit changes with opening and closing absolute deviations. | Verify each requested endpoint and the actual elapsed time. Coincidence does not establish issuance, redemption or causation. |
| Concentration | How much of this selected panel belongs to each coin? | Compare reported USD market caps for two or more aligned assets with known values and a positive total | Keep this share specific to the named panel. A change in asset selection or price can alter concentration. |

## 4. Result Delivery

**Result.** Report the comparison, source times, fixed targets, signed spot deviations, rolling gaps and circulating units. State which price or supply questions remain unresolved.

**Rationale.** Include exact IDs, receipt IDs, benchmark assumptions, requested band, time tolerance, denominator and missing values. Explain whether the observation covers a single page or multiple dated readings.

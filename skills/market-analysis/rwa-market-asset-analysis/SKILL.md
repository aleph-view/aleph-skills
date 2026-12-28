---
name: rwa-market-asset-analysis
description: Measure reported daily capitalization changes for a tokenized real-world
  product and compare its value, turnover and concentration with a fixed list of peer
  tokens.
metadata:
  id: skill:rwa-market-asset-analysis
  version: 1.0.0
  category: Market Analysis
---

# RWA Market & Asset Analysis

## 1. Definition

### Core Capability and Objective

How much did a named tokenized product's market capitalization change over 24 hours? Compare that change with its reported price movement and measure its share of a fixed peer group.

### Applicability and Scope

Use for a tokenized government securities fund, a commodity token or another identified real-world claim. Compare current USD capitalization with the implied level a day earlier. Use a peer group for concentration and trading activity.

### Research Subject

Identify each product by its exact coin ID, name and symbol. Verify its economic identity separately. A name change can leave an older ID in place. Keep governance tokens, different share classes, underlying securities and wrappers distinct. Do not count one product twice.

### Input Parameters

Require one primary product ID. Choose any peer IDs before examining the ranking and explain why they belong. Default to updates in the hour before receipt and peer times within five minutes of the primary update. Set different limits explicitly when warranted.

### Capability Limits

Reported token market capitalization cannot establish fund AUM, issuer reserves, redemption rights or net subscriptions. One market ID can span deployments. A monthly or single-chain question requires historical observations at that precise scope. Displayed price precision can hide small changes.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Product ID, name, symbol, USD cap and price, daily changes, reported trading volume and update time | vs_currency, ids, page, per_page, order, price_change_percentage | One token market observation per returned coin ID |

Use `search_datasets` and `load_resource(id="data:market.coins.markets")`. Reuse an existing USD page if it covers the requested IDs and times. Otherwise check authorization and price before a `query_data` REST request with `dataset_id="data:market.coins.markets"`, a fresh request UUID and `presentation="saved"`. For USTB use `params={"vs_currency":"usd","ids":"superstate-short-duration-us-government-securities-fund-ustb","order":"market_cap_desc","page":1,"per_page":100,"price_change_percentage":"24h"}`. Replace the ID for other products and append comma-separated exact peer IDs if needed. Stop at denied access or an unknown cost.

Read the complete `result.coins` page via `read_result` cursors. Compare original request filters with actual returned IDs because saved parameters may include default names or symbols. Verify target, peers, unit and dates from individual rows. A full page can leave other products unobserved. An absent ID means coverage is incomplete.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Size, activity and price | market_cap, total_volume, current_price, price_change_percentage_24h, last_updated | USD values, reported price change in percent and the product update time. |
| Derived | Implied earlier capitalization | market_cap − market_cap_change_24h | USD over the reported rolling day. A negative implied level is unusable. |
| Derived | Daily change | 100 × reported change / implied earlier capitalization | Percent on positive prior values. Compare the same eligible products in both totals. |
| Derived | Concentration | Share = 100 × product cap / total eligible cap. HHI = sum of squared percentage shares. | Percent and a 0–10,000 scale within the selected group. |
| Derived | Activity ratio | 100 × sum of total_volume / sum of market_cap on positive-cap rows with known volume | Percent of the matched sample, with capitalization coverage. |

> **Note** Use reported capitalization directly. Multiplying rounded prices by displayed supply may produce a different number. Keep measured zero volume separate from unknown volume. Zero denominators leave ratios undefined. Preserve missing and unaligned IDs.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:rwa-market-asset-analysis/scripts/analyze.py` | Verify time and product IDs, reconstruct the prior level, rank selected products and compute matched concentration and activity. |

> **Note** Call `run_python` with this `script_path`, the saved `result_id`, `args=["--product","superstate-short-duration-us-government-securities-fund-ustb","--peer","blackrock-usd-institutional-digital-liquidity-fund"]` and `presentation="saved"`. Repeat `--peer ID` for other selected products. Use `--age-s N` and `--skew-s N` for time limits. Read `result.stdout` as JSON. Replay locally with `python3 scripts/analyze.py RESULT_ID.json --product PRODUCT_ID --peer PEER_ID`. Use the original result ID as file stem. Exit 2 indicates insufficient evidence.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Product change | Did reported value grow? | Compare current and implied prior capitalization, then compare the direction of the reported price change. | A flat quoted price alongside growth cannot prove issuance. Timing, repricing and changes in coverage matter. |
| Peer concentration | Which selected exposures dominate? | Compare shares and HHI for at least two eligible products, plus top-three share for more than three. | A changed watchlist can change concentration mechanically. Missing products limit the result to observed peers. |
| Trading activity | Which products report the greatest activity relative to size? | Compare individual volume-to-cap ratios with the matched group ratio. | Reported zero trading volume cannot establish an absence of transfers or primary-market subscriptions. |

## 4. Result Delivery

**Result.** Give the exact target, update time, current and implied prior USD capitalization, change and price context. State the peer set, shares, concentration and matched activity as requested. Disclose excluded IDs and any partial coverage.

**Rationale.** Retain original filters, source and calculation IDs, names, symbols, row positions and dates. State the aggregation scope and any unresolved legal identity or pricing issue. Preserve the last valid baseline when a repeat fails.

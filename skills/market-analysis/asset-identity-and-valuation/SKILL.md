---
name: asset-identity-and-valuation
description: Resolve a major coin or altcoin by name, symbol, market ID or network-qualified
  contract. Verify its contract mappings, dated valuation and original discovery-board
  selection.
metadata:
  id: skill:asset-identity-and-valuation
  version: 1.2.2
  category: Market Analysis
---

# Asset Identity and Valuation

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Identify the asset before attributing a price, supply or discovery decision to it. Deliver the confirmed asset ID or the candidates that still require disambiguation.

### Applicability and Scope

Use for “Which token does this ticker refer to?”, “How much of its supply is circulating?” or “Why was this coin on my shortlist at the time?” A profile alone answers an identity request.

### Research Subject

One crypto asset. The same symbol can belong to multiple IDs. The same ID can map to contracts on multiple platforms. A native coin can have an empty platform map.

### Input Parameters

Supply a name, symbol, explicit coin ID, or asset platform ID plus contract address. A discovery follow-up also takes the selected coin and the saved screening calculation. Request USD valuation when relevant. Use the latest dated quote for a current profile, or the user’s cutoff for a historical one. For “why then?”, use the original scan time.

### Capability Limits

A catalog mapping establishes the provider’s identity for the asset. Contract controls require chain evidence. An FDV comparison describes the valuation at the quoted price. Future unlock dates, sizes and sale intentions require separate evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.details` | Coin Data by ID | Confirms the selected ID, its platform map, categories and official links. | `id` — asset ID | One coin profile |

Use `load_resource(id="data:market.coins.details")`, then `query_data(method="rest", dataset_id="data:market.coins.details", params={"id":"ethereum","localization":false,"tickers":false,"market_data":false}, presentation="saved")`. Read the matching row in `result.coins`.

Choose these sources for name lookup, a contract lookup or a valuation request.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.search_id_map.search` | Search Queries | Returns potential coin IDs in the coins collection. | `query` — supplied name or symbol | One catalog match |
| `market.coins.details_by_contract` | Coin Data by Token Address | Resolves the coin through its platform mapping. | `id` — asset platform ID, `contract_address` — address on that platform | One coin profile for the requested contract |
| `market.coins.markets` | Coins List with Market Data | Returns supply, rank, market cap and fully diluted valuation (FDV). | `vs_currency` — quote currency | One coin per market snapshot |

Load each selected `data:<ID>` and save its REST query the same way. For markets set `ids=<confirmed coin ID>` and `vs_currency=usd`. All three expose `result.coins`. The discovery input is a saved screening calculation whose decoded `result.stdout` contains the original board, shortlist and scan time.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Identity and mappings | `coins[].id`, `name`, `symbol`, `platforms[platform_id]`, `links.homepage` on the details row | Provider ID and addresses by platform |
| Native | Dated quote and supply | Markets row’s `current_price`, `market_cap`, `fully_diluted_valuation`, `market_cap_rank`, `circulating_supply`, `total_supply`, `max_supply`, `last_updated` | USD per coin, USD values, rank, coin units and observation time |
| Derived | Circulating share of total supply | `100 × circulating_supply / total_supply` | Percent of reported total supply in circulation |
| Derived | Circulating cap as a share of FDV | `100 × market_cap / fully_diluted_valuation` | Percent comparing the two reported valuations |
| Native | Discovery observation | Original board time, search rank, rolling market figures and displayed coin IDs | Search rank and whether the coin appeared in the displayed list |

> **Note** Join by ID. Calculate ratios from a single dated USD row with nonnegative inputs and a positive denominator. Preserve null quantities. Use the provider’s update time, or the dated retrieval time when it is absent. A quote after the cutoff or without a verifiable time leaves historical valuation unavailable.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:asset-identity-and-valuation/scripts/profile.py` | Resolve a search receipt or verify a details receipt, then attach eligible valuation and saved discovery evidence. |

> **Note** Call `run_python(script_path="script:asset-identity-and-valuation/scripts/profile.py", result_id=<saved result_id>, args=[], presentation="saved")`. On a details receipt add `--markets <markets result_id>`, `--as-of <Unix seconds>` or `--discovery <screening calculation result_id>` as needed. Decode the saved calculation’s `result.stdout`. A resolved search result still needs the details lookup.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Resolve identity | A ticker is shared or the input is a contract. | Compare exact case-folded name, symbol or ID across distinct IDs. For a contract, check the address on the specified platform. Compare EVM hex addresses case-insensitively and preserve other address casing. | With multiple exact or only fuzzy matches, show candidate IDs, names and ranks and ask which asset the user means. Rank alone cannot resolve the match. |
| Compare valuation and supply | How much is in circulation, or what was the cap then? | Report the two raw quantities for each requested ratio and check the quote against the cutoff. | The cap/FDV and circulating/total percentages can differ because their denominators can describe different supplies. |
| Reconstruct a selection | Why did a prior scan surface this coin? | Match the coin ID on the saved board. Check its search rank and the display limit. Interpret historical price screens using the rule saved in that report. | Preserve original rank, signed move and timestamp separately from any later quote. Legacy reports default to both directions and three displayed coins. If the report or row is missing, identify caller-supplied facts and leave membership unverified. |

## 4. Result Delivery

**Result.** Give the confirmed identity or a short candidate list. Include the requested mappings, dated valuation or original board row. For historical questions, state which facts were observable by the cutoff.

**Rationale.** Cite the matching ID and platform evidence, valuation update and retrieval times, and source and calculation receipt IDs. For a discovery decision include the original board receipt, scan time, search rank and displayed membership.

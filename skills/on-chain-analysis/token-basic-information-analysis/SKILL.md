---
name: token-basic-information-analysis
description: Look up a token’s project details, price and main trading pools, or a
  DEX pool’s pair, liquidity and trading activity through Aleph L4.
metadata:
  id: skill:token-basic-information-analysis
  version: 3.0.1
  category: On-chain Analysis
---

# Token and pool basic information

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Answer the user's question by choosing the relevant Aleph L4 datasets and fields.

### Applicability and Scope

Use for questions about a particular token, a pool, or either token in that pool.

### Research Subject

Identify the token or pool by network and address. Match a named pool member by its token address.

### Input Parameters

Accept a token name, symbol, token address or pool address, plus the network when known. If several assets match, ask which chain or contract the user means.

### Capability Limits

L4 returns the information available for its indexed tokens and pools. Historical questions require a snapshot from the requested time.

## 2. Data & Metrics

### Data Sources

Pass the selected ID to Aleph `query_data` as `dataset_id="data:<ID>"` with `method="rest"` and the parameters below.

| ID | name | description | input | grain |
| --- | --- | --- | --- | --- |
| `onchain:tokens:metadata` | Token Metadata by Address | Name, symbol, contract or mint, decimals, image, categories, project description, websites and social accounts. | `network`, `address` | One token |
| `onchain:tokens:market_data` | Token Market Data by Address | USD price, total supply, market cap, fully diluted valuation (FDV), 24h volume, reserves across indexed pools and last trade time. | `network`, `address` | One token |
| `onchain:pools:top_by_token` | Top Pools by Token Address | Main pools for a token, including pool address, pair, DEX, liquidity and 24h volume. | `network`, `token_address` | One pool per row |
| `onchain:pools:info` | Pool by Address | Pair, DEX, fee, creation time, prices, exchange rate, liquidity, volume, buy and sell counts and price change. Add `include_composition=true` for balances and USD liquidity on each side. Use `include_volume_breakdown=true` for buy and sell volumes. | `network`, `address` (pool) | One pool |
| `onchain:pools:token_metadata` | Token Metadata by Pool Address | Each pool member’s name, symbol, address, decimals, image, description, websites and social accounts. | `network`, `pool_address` | One token per row |
| `onchain:search_id_map:search_pools` | Search Pools & Tokens | Matching pools with network, pool address, pair and token identities. | `query`, optional `network` | One matching pool per row |

Read token records from `result.tokens[]` and pool records from `result.pools[]`. Both token metadata datasets can also return holder count and ownership percentages by group when available. For pair and exchange names on a pool lookup, listing or search, use `include=base_token,quote_token,dex`.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
| --- | --- | --- | --- |
| Native | Token price and supply | `price_usd`, `normalized_total_supply` | USD per token and total supply in token units. |
| Native | Token valuation | `market_cap_usd`, `fdv_usd` | Reported market cap and fully diluted valuation, in USD. |
| Native | Reserves | Token `total_reserve_in_usd`, pool `reserve_in_usd` | USD value of this token held across indexed pools, or total USD liquidity of both sides in one pool. |
| Native | Trading volume | `volume_usd.h24` | USD traded over 24 hours for the selected token or pool. |
| Native | Pool activity | `transactions.h24.buys`, `transactions.h24.sells`, `price_change_percentage.h24` | Buy and sell counts and percentage price change over 24 hours. |

> **Note** Use the requested window when available. If L4 omits a requested value, say it is unavailable.

## 3. Analysis Methods

Choose the dataset for the subject and fields requested. For a pool's liquidity, use Pool by Address. For the two tokens' websites, use Token Metadata by Pool Address. Combine the results when the user asks for both.

| Method | When to use it | Measures and benchmark | Interpretation |
| --- | --- | --- | --- |
| Direct lookup | The user asks for basic information. | Read the requested fields for the matching address. | Each figure describes the token or pool that supplied it. |

## 4. Result Delivery

**Result.** Give the requested facts. A website question needs just the link. For a general overview, give a few identifying details and market figures.

**Rationale.** Label market figures with their unit and time. For volume, trade counts and price changes, name the window. Identify the L4 dataset when the figure needs attribution.

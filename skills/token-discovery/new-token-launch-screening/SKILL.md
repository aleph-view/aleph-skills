---
name: new-token-launch-screening
description: Discover newly issued on-chain tokens in new GeckoTerminal pools. Screen
  a global or network board for recent contract deployments or mints, then compare
  opening and recent buying addresses among launches of similar age.
metadata:
  id: skill:new-token-launch-screening
  version: 1.2.3
  category: Token Discovery
---

# New Token Launch Screening

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

## 1. Definition

### Core Capability and Objective

Which tokens were issued recently and still attracted multiple buying addresses after their pool opened? Return a dated shortlist, the evidence of issuance and buying, and the disposition of the sampled launches.

### Applicability and Scope

Use for discovery across new pools, such as “On Base, which of yesterday's launches still have buyers?” A saved board can answer how its original cohort looks at a later cutoff. A question about who bought one identified token, its price or its holders goes directly to that token's analysis. Carry its original observation into the follow-up.

### Research Subject

Start from pool rows. Match both base and quote token relationships to the pool's network. Exclude native settlement assets and their canonical wrapped native token. Identify a token by network and contract or mint, preserving Solana case. Select its earliest **sampled** pool, breaking opening-time ties by pool address. Deduplicate overlapping pages by network and pool, retaining the latest reserve observation. The same ticker can represent several assets.

### Input Parameters

- **Scope.** Default to global Megafilter pages 1–3. Use network pages for a named chain. Honor explicit pages (1–10). Report each page retrieved and each failed page. Check access and the remaining read budget before requesting additional pages.
- **Supplemental coverage.** For an unrestricted global scan with a cap of at least ten minutes, supplement with page 1 on each network with a verified issuance route only when all observed candidates are too young or all observed networks lack support. Keep requested page and chain limits.
- **Age and sort.** Apply the exact positive age cap up to 24 hours (default 24) to both issuance and pool opening, endpoints inclusive. Use fractional hours for minutes. Order the board by the closest of 5m, 1h, 6h and 24h trending by absolute elapsed time, shorter on ties. Four hours selects `h6_trending` with a four-hour age cap. Honor an explicit trend period or newest-first (`pool_created_at_desc`). Optional nonnegative floors are 24h USD volume, fully diluted USD valuation, holder count and 24h buy count. Apply only requested floors.
- **Recheck.** For saved pages reproduce the original selection, scope and page numbers. Freeze T at the latest board observation or use an explicitly supplied later observed UTC cutoff. Reuse the original members, both token sides, thresholds and pool. Request window evidence covering that T.

### Capability Limits

A new pool can trade an old token. Deployment or mint initialization dates the contract on that chain. Earlier markets, bridging or migration can precede the sampled opening. Address counts can include routers and bots, and the same buyer can appear in both windows. Pool reserve is the USD value reported at its own observation time. Executable depth, ownership identity and prospective returns require other evidence.

Verify issuance on Solana with finalized mint instructions. For EVM, keep pool discovery separate from verified issuance. Ignore deployment query suggestions and leave issuance unverified without independent transaction evidence. Pool creation alone is insufficient.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:pools:filter` | Pool Screener | Megafilter pool identities, creation times, token relationships and reserves. | No required parameters | One pool per board row. |
| `onchain:trades_liquidity_events:pool_trades` | Trades by Pool Address | Latest indexed swaps used to measure both windows when covered. | `network` provider network ID, `pool_address` selected pool | One swap event. |

Load each definition with `load_resource(id="data:<raw ID>")`. The fresh Megafilter board requires CoinGecko Analyst access or higher. Generate one board request per page using the script below. Submit its parameters via `query_data(method="rest", dataset_id="data:onchain:pools:filter", params=..., as_file=true)`. Supply a UUID request ID for billed reads. Keep the full result ID, request and observation time. On a nonretryable page error, record that page and error reference. Continue only with other pages already in the requested scope. If the sole requested page fails, finish with unknown coverage. A fresh latest-pools endpoint sorts by creation time and cannot recover a missing Megafilter page selected by trending rank. Board rows are in `result.pools`. Run the plan before retrieving individual tokens. For each mature pool read `result.trades` with its network and exact pool address, the default one-day trade scope and no volume filter. One read can cover both windows and both target sides.

Use the following data when the standard trade history is truncated, when rechecking previously saved latest-pool pages, or when verifying a mature token on the corresponding chain.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:trades_liquidity_events:pool_trades_range` | Trades within Time Range by Pool Address | Swaps in a specified interval, with a continuation cursor. | `network` provider ID, `pool_address` selected pool, `from` interval start, `to` interval end | One swap event. |
| `onchain:new_trending_pools:new_pools_all` | New Pools List | Archived global latest-pools board. | No required parameters | One pool per page row. |
| `onchain:new_trending_pools:new_pools` | New Pools by Network | Archived network latest-pools board. | `network` provider network ID | One pool per page row. |
| `solana.get_transactions_for_address` | Solana getTransactionsForAddress | Finalized transaction history for the mint. | `address` exact mint public key | One transaction, including its instructions. |
| `base.eth_get_transaction_receipt` | Base eth_getTransactionReceipt | Deployment status and emitted logs. | `transaction_hash` deployment transaction | One transaction receipt. |
| `ethereum.eth_get_transaction_receipt` | Ethereum eth_getTransactionReceipt | Deployment status and emitted logs. | `transaction_hash` deployment transaction | One transaction receipt. |
| `bsc.eth_get_transaction_receipt` | BNB Smart Chain (BSC) eth_getTransactionReceipt | Deployment status and emitted logs. | `transaction_hash` deployment transaction | One transaction receipt. |
| `arbitrum.eth_get_transaction_receipt` | Arbitrum One eth_getTransactionReceipt | Deployment status and emitted logs. | `transaction_hash` deployment transaction | One transaction receipt. |
| `base.eth_get_code` | Base eth_getCode | Historical runtime bytecode at deployment. | `address` token contract, `block` hex block number | One code lookup at one block. |
| `ethereum.eth_get_code` | Ethereum eth_getCode | Historical runtime bytecode at deployment. | `address` token contract, `block` hex block number | One code lookup at one block. |
| `bsc.eth_get_code` | BNB Smart Chain (BSC) eth_getCode | Historical runtime bytecode at deployment. | `address` token contract, `block` hex block number | One code lookup at one block. |
| `arbitrum.eth_get_code` | Arbitrum One eth_getCode | Historical runtime bytecode at deployment. | `address` token contract, `block` hex block number | One code lookup at one block. |

Load conditional definitions with the same `data:` prefix. For a range read, use Unix seconds for the exact window, `per_page=300`, and follow `result.context[0].next_cursor` unchanged with otherwise identical parameters. Saved UTC dates (midnight), offset-free ISO minutes (UTC) and offset-bearing timestamps can also establish the bounds. A capped standard read must reach strictly before the window start. A range requires complete pagination. Keep failed reads and the affected scope alongside the calculation.

For Solana, query the mint with `config={"sortOrder":"asc","limit":2,"transactionDetails":"full","commitment":"finalized","encoding":"jsonParsed","maxSupportedTransactionVersion":0,"filters":{"status":"succeeded"}}`. Continue using `result.page[0].next_cursor` as `config.paginationToken` as needed. Use successful `result.transactions` containing an outer or inner SPL Token or Token-2022 `initializeMint` or `initializeMint2` naming that mint.


### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Pool opening and reserve | `pools[].pool_created_at`, `pools[].reserve_in_usd` | UTC opening and USD reserve at board observation. |
| Derived | Pool and issuance age | `T − pool_created_at` and `T − issued_at`, where issuance is verified EVM `to_unixtime(block_time)` or Solana `transactions[].block_time` | Seconds. Issuance must be at or before pool opening and both ages within the cap. |
| Derived | Buying addresses per window | Count distinct nonempty `trades[].tx_from_address` where `to_token_address` equals the target and `from_token_address` equals the paired token. | Addresses per five minutes. Works for either target side. |
| Derived | Swaps and turnover per window | Count distinct `trades[].resource_id` and sum their `volume_in_usd` across both directions. | Events and USD per five minutes. One transaction can contain several events. |
| Derived | Sustained buying | Verified issuance and covered windows with opening buyers ≥ 1 and recent buyers ≥ 2. | Screening rule for membership. |
| Derived | Same-age rank | Within each elapsed-age band, sort qualifiers by recent buyers descending, recent USD turnover descending (unknown last), then network and token address ascending. | One-based rank among qualifying sampled peers. |

> **Note** P is the selected pool's opening time. Measure the first five minutes starting at pool creation [P, P+5m) and the last five minutes ending at the cutoff [T−5m, T), using UTC event time `block_timestamp`. At pool age ten minutes the windows first become disjoint. Age bands are [10m,30m), [30m,1h), [1h,6h) and [6h,24h]. The 1/2 buyer thresholds are the screen's convention. Count zero only on a covered window. Missing USD value makes that window's turnover unknown while address counts can remain usable. If complete receipts disagree on in-window event identities or readings, retain their IDs and mark the affected window unresolved. Another window can still have a usable reading.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:new-token-launch-screening/scripts/board_request.py` | Build one reproducible Megafilter request for the selected age, page, network, order and floors. |
| `script:new-token-launch-screening/scripts/screen.py` | Plan chain reads from saved board pages, then reconcile issuance and swaps, assign dispositions and rank peers. |

> **Note** Start with `run_python(script_path="script:new-token-launch-screening/scripts/board_request.py", args=["--chain","base","--page","2","--hours","24"])`. Omit the chain for a global scan. For a saved page call `run_python(script_path="script:new-token-launch-screening/scripts/screen.py", result_id=<board result_id>, args=["--plan"], as_file=true)`. Add `--board ID` per additional page and pass the same `--hours`, explicit `--sort` and recheck `--as-of` when applicable. Use the same arguments without `--plan` for the final calculation, adding `--evidence` followed by comma-separated issuance and trade receipt IDs. Read the JSON in the calculation's stdout. Keep the final calculation ID for follow-up.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Verify a launch | A fresh pool appears on the board. | Compare verified contract or mint time with T minus the age cap and P. Check both token sides. | Old issuance identifies an existing asset in a new pool. Conflicting times, a later issuance than P or missing confirmation leave the launch unresolved. |
| Compare continued buying | Which recent launches still attracted buyers after opening? | Apply the opening and recent thresholds on two fully covered windows in the same pool. Compare the two USD totals and the reserve snapshot. | Several recent addresses can coexist with steeply lower turnover. A covered window below its threshold establishes exclusion even when the other window is missing. |
| Rank comparable launches | Which qualifying launch had the broadest recent buying for its age? | Compare recent distinct buyers within the elapsed-age band and break ties using recent turnover. | Rank depends on the pages, coverage and observation time. Aggregate address counts alone cannot establish how many wallets returned between windows. |
| Recheck a cohort or selected result | Revisit an earlier shortlist, or explain one token from it. | Keep the page, contract, pool, side and opening fixed. For a cohort recheck move only T and the recent window. For a named follow-up pass identity, both intervals, original cutoff and receipt IDs to the relevant single-token analysis. | A later reserve snapshot or new board cannot establish what was visible on the original board. For young pools give P+10m as the earliest possible recheck if the age cap permits. |

## 4. Result Delivery

**Result.** Lead with the number of verified matches in the observed pages, board scope and sort, UTC cutoff, distinct pools and supported tokens. List candidates by age band and peer rank. Distinguish a complete zero-match sample, proven exclusions, too-young tokens and unresolved issuance or trading windows. Name missing pages and unsupported networks. A board retrieval failure leaves the number of matches unknown.

**Rationale.** Give each candidate's network, token, pool, target side, issuance time and transaction, age, both UTC intervals, buyer counts, USD turnover and reserve with its observation time. Label the opening interval “first five minutes after pool creation” or use its actual UTC bounds as the heading. For a short shortlist, put the full pool address, issuance transaction hash and timestamped USD reserve on one evidence line per match. Include the board, issuance, trade and calculation receipt IDs. For a conflict, name the affected window and its receipts. For a follow-up about one candidate, preserve those identifiers and the original cutoff.

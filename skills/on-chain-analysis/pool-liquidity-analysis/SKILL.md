---
name: pool-liquidity-analysis
description: Rank a token's traded pools by 24h volume, measure gross LP principal
  added and removed over a chosen interval, measure changes in pool reserves and local
  depth, and verify LP deposits, withdrawals or direct migrations against chain records.
metadata:
  id: skill:pool-liquidity-analysis
  version: 1.4.3
  category: On-chain Analysis
---

# Pool Liquidity Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Identify the pools that account for the token’s observed trading activity and measure how much principal LPs added or removed in a selected pool. For an explicit request about reserves, execution depth, valuation or migration, use the additional historical reads.

### Applicability and Scope

A token address and network support first-page GeckoTerminal venue discovery. The pool's chain and protocol guide historical LP event discovery. “Did LPs withdraw from this pool?” needs an identified pool and interval. Uniswap v2/v3/v4 historical state and event reads cover Ethereum, Base, Arbitrum One, BNB Smart Chain and Avalanche C-Chain, subject to historical RPC access. For Optimism v4 LP counts, use a supplied log receipt only after checking the manager, pool ID, event signatures, block range and complete coverage. The request planner can describe the input. Do not dispatch its Optimism log request without a confirmed live contract. If evidence is missing, leave the count unknown. Solana supports finalized PumpSwap deposits and withdrawals.

### Research Subject

A current row is a pool on one network. Group paginated rows by network and pool identifier. A historical observation is the state of that pool at a finalized block or an LP instruction in a particular transaction. Use the v4 pool ID and manager to identify a v4 pool. Multiple pools with the same assets can have different fees, depths and changes.

### Input Parameters

- **Traded pools.** Supply the GeckoTerminal network ID and token contract or mint. Request page 1 sorted by 24h USD volume.
- **Current liquidity snapshot.** Supply the GeckoTerminal network ID (for example, `eth`) and the pool or token address. For a pool, read its current USD reserves. For a token, read its ranked pools and record the pages covered.
- **Historical change.** Supply the pool and window. For version-specific EVM RPC reads, determine the version from the deployment and resolve UTC endpoints to finalized blocks. The opening block provides the baseline and the closing block is included in the event interval. For PumpSwap select inclusive slot or Unix-time bounds. For USD attribution supply the two chain-specific USD feeds, verified decimals and feed freshness limits. For migration supply a destination pool and use the same block interval for both.
- **Scope selection.** An LP-event question only needs filtered events. Reserve comparisons use two states. Fetch swaps, LP cash movements and valuations when the user asks what drove a change. The historical scope keys and exact script arguments are in the [retrieval guide](references/historical-reads.md).

### Capability Limits

GeckoTerminal reports reserves for indexed pools. A ranked token page covers only the pools it returns. Record any page limit or failed request when reporting coverage. A verified pool can still have a dated RPC valuation. Cash settlement for a v4 modification, a routed migration, and fees or assets held by a hook require their own evidence. A gap in logs or history pages limits observed counts to lower bounds.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:pools:top_by_token` | Top Pools by Token Address | GeckoTerminal first page ranked by 24h volume. | `network`, `token_address`, `page=1`, `sort=h24_volume_usd_desc`, `include=base_token,quote_token,dex`. | One listed pool. |
| `l4:bitquery.Solana.DEXPools` | Solana DEX pool events | Pool instructions and balance changes within the most recent 12 hours. | Realtime dataset, covered program, pool and time interval. | One indexed pool event before aggregation. |
| `l4:bitquery.EVM.DEXPoolEvents` | EVM DEX pool events | Classify indexed pool activity and count supported LP actions by event signature. The liquidity fields report pool reserves. | Realtime dataset, network, pool identifier, LP signature and time interval. | One indexed pool event before aggregation. |
| `l4:bitquery.EVM.Events` | Decoded EVM contract events | Read LP principal amounts from event arguments within the most recent 24 hours on supported EVM networks. | Realtime dataset, network, emitting contract, LP event signature and time interval. Include the pool ID for shared managers. | One emitted contract log. |
| `onchain:pools:info` | Pool Data by Address | Current pool reserves in USD. | `network` is the GeckoTerminal network ID and `address` is the pool address. | One pool at lookup time. |

For “where does the token trade?”, call `data:onchain:pools:top_by_token` once with the first-page parameters above. Read `pools[].volume_usd.h24`, `reserve_in_usd`, `address` and `relationships.dex.data.id`. Retain the token relationships and network. Label any volume share with its first-page denominator.

For LP additions and removals, select the Bitquery realtime table by chain. Use `Solana.DEXPools` for the most recent 12 hours on Solana. For the most recent 24 hours on supported EVM networks, use `EVM.DEXPoolEvents` for indexed pool actions and `EVM.Events` for decoded principal amounts or protocols requiring a signed liquidity delta. Report uncovered intervals. [Pool event selection](references/lp-event-sources.md)

For the current reserves of a known pool, load `load_resource(id="data:onchain:pools:info")`. Call `query_data(method="rest", dataset_id="data:onchain:pools:info", params={"network":"eth","address":"0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640"}, request_id=<UUID>, presentation="saved")` and read `result.pools[0].reserve_in_usd`. For a token pool list, use `data:onchain:pools:top_by_token` with the token address. If more pages are needed, increment `page` and record the last page observed.

For historical questions, select the applicable chain and operation below. The script builds the exact filter, calldata or query configuration. Inspect the corresponding `data:` resource, prefix the emitted raw dataset ID with `data:` on the MCP call and retain its saved result ID. Read `result.logs[].log`, `result.calls[].return_data`, `result.blocks[].block`, `result.receipts[].receipt` or the Solana `result.transactions` and `result.page` according to the operation.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_logs` | Ethereum eth_getLogs | Pool- or manager-filtered interval events. | `filter` specifies contract, topics and block bounds. | One matching event log. |
| `base.eth_get_logs` | Base eth_getLogs | Pool- or manager-filtered interval events. | `filter` specifies contract, topics and block bounds. | One matching event log. |
| `arbitrum.eth_get_logs` | Arbitrum One eth_getLogs | Pool- or manager-filtered interval events. | `filter` specifies contract, topics and block bounds. | One matching event log. |
| `bsc.eth_get_logs` | BNB Smart Chain (BSC) eth_getLogs | Pool- or manager-filtered interval events. | `filter` specifies contract, topics and block bounds. | One matching event log. |
| `avalanche.eth_get_logs` | Avalanche C-Chain eth_getLogs | Pool- or manager-filtered interval events. | `filter` specifies contract, topics and block bounds. | One matching event log. |
| `ethereum.eth_call` | Ethereum eth_call | Reads ABI-encoded values at a selected block. | `transaction` contains the called address and calldata. | One contract call return. |
| `base.eth_call` | Base eth_call | Reads ABI-encoded values at a selected block. | `transaction` contains the called address and calldata. | One contract call return. |
| `arbitrum.eth_call` | Arbitrum One eth_call | Reads ABI-encoded values at a selected block. | `transaction` contains the called address and calldata. | One contract call return. |
| `bsc.eth_call` | BNB Smart Chain (BSC) eth_call | Reads ABI-encoded values at a selected block. | `transaction` contains the called address and calldata. | One contract call return. |
| `avalanche.eth_call` | Avalanche C-Chain eth_call | Reads ABI-encoded values at a selected block. | `transaction` contains the called address and calldata. | One contract call return. |
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Resolves the header for a pinned block. | `block` is a number/tag, `full_transactions` selects full transaction objects (use false). | One block. |
| `base.eth_get_block_by_number` | Base eth_getBlockByNumber | Resolves the header for a pinned block. | `block` is a number/tag, `full_transactions` selects full transaction objects (use false). | One block. |
| `arbitrum.eth_get_block_by_number` | Arbitrum One eth_getBlockByNumber | Resolves the header for a pinned block. | `block` is a number/tag, `full_transactions` selects full transaction objects (use false). | One block. |
| `bsc.eth_get_block_by_number` | BNB Smart Chain (BSC) eth_getBlockByNumber | Resolves the header for a pinned block. | `block` is a number/tag, `full_transactions` selects full transaction objects (use false). | One block. |
| `avalanche.eth_get_block_by_number` | Avalanche C-Chain eth_getBlockByNumber | Resolves the header for a pinned block. | `block` is a number/tag, `full_transactions` selects full transaction objects (use false). | One block. |
| `ethereum.eth_get_transaction_receipt` | Ethereum eth_getTransactionReceipt | Reads inclusion, status, transfers and logs for a transaction. | `transaction_hash` identifies the mined transaction. | One transaction receipt. |
| `base.eth_get_transaction_receipt` | Base eth_getTransactionReceipt | Reads inclusion, status, transfers and logs for a transaction. | `transaction_hash` identifies the mined transaction. | One transaction receipt. |
| `arbitrum.eth_get_transaction_receipt` | Arbitrum One eth_getTransactionReceipt | Reads inclusion, status, transfers and logs for a transaction. | `transaction_hash` identifies the mined transaction. | One transaction receipt. |
| `bsc.eth_get_transaction_receipt` | BNB Smart Chain (BSC) eth_getTransactionReceipt | Reads inclusion, status, transfers and logs for a transaction. | `transaction_hash` identifies the mined transaction. | One transaction receipt. |
| `avalanche.eth_get_transaction_receipt` | Avalanche C-Chain eth_getTransactionReceipt | Reads inclusion, status, transfers and logs for a transaction. | `transaction_hash` identifies the mined transaction. | One transaction receipt. |
| `solana.get_transactions_for_address` | Solana getTransactionsForAddress | Retrieves paginated finalized PumpSwap transaction history. | `address` is the pool account. | One transaction for the queried account. |

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Rolling 24h pool volume and current reserves | GeckoTerminal `pools[].volume_usd.h24` and `pools[].reserve_in_usd`. | USD per pool. Volume determines rank. Reserves are a snapshot at capture. |
| Derived | Pool rank and share of first-page volume | On the given network, deduplicate by pool address or pool ID. Rank by descending 24h volume. Share = 100 × pool volume / sum of volumes on that page. | Rank and percent. A multi-asset pool reports whole-pool volume. |
| Derived | Top-three share | 100 × sum of the three largest pool volumes / the same first-page total. Use all returned pools if fewer than three. | Percent. Quote the number of pools in the denominator. |
| Derived | LP additions and removals | For each direction, count unique successful LP events and sum each asset’s realized principal separately, using its on-chain decimals. | Event counts and native units. |
| Derived | Net LP principal per asset | Gross additions less gross removals over the same pool and UTC interval. For separately emitted initial funding, also show initial + adds − removals when the window includes creation. | Signed native units per asset. For EVM Mint, the first funding is already included in additions. |

> **Note** An unknown reserve leaves volume metrics intact. If any page volume is missing, rank known values and leave page shares unavailable. A zero denominator gives undefined shares. Map token order by address, convert raw atoms before display and round only the final figures. Report observed LP activity when coverage is partial and leave the full-window net undetermined. Keep a missing amount unknown for the affected asset even if the event count is known.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:pool-liquidity-analysis/scripts/pool_metrics.py` | Calculate first-page pool shares from `top_by_token`. |
| `script:pool-liquidity-analysis/scripts/liquidity.py` | Prepare filtered EVM reads and reconcile finalized states, LP events, swaps, depth and USD attribution. |
| `script:pool-liquidity-analysis/scripts/pumpswap.py` | Prepare address-history pages and match finalized PumpSwap LP actions to settlement amounts. |
| `script:pool-liquidity-analysis/scripts/migration.py` | Trace same-transaction cash movements linking two measured pools. |

> **Note** For a saved GeckoTerminal first page, pass its `result_id` to `run_python(script_path="script:pool-liquidity-analysis/scripts/pool_metrics.py", result_id=<ID>, args=[])`. For optional RPC reads use `run_python(script_path=<script ID>, args=[...])` to prepare requests. Pass the first snapshot from `query_data(..., presentation="saved")` to `run_python(script_path=<script ID>, result_id=<snapshot ID>, args=[...])` and the other snapshot IDs through `--receipt-ids` as a JSON array. Use the same scope throughout. [Historical retrieval and migration](references/historical-reads.md)

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Trading venue distribution | Which pools account for this token’s trading on this chain? | Use GeckoTerminal page 1 sorted by 24h volume. Rank each pool and show pair, DEX, pool ID, volume, page share and reported reserves. Compare the leader’s share with the combined top-three share. | Name the leading venues with percentages. For multi-asset pools, label volume as whole-pool activity. The denominator covers the pools on this page. |
| LP principal flow | Over the selected interval, did providers add or remove principal from this pool, and how much? | Use one pool, a common UTC interval and the two asset identities. Report add/remove counts and gross amounts, then net per asset against zero. Separate initialization where identifiable. | Report the direction for each asset. Opposing signs imply a mixed result in native units. With equal additions and removals, report offsetting activity. Zero events requires complete coverage of both directions. |

For a token-level request with no named pool, analyze the highest-volume first-page pool and identify that choice. State ties at the top. If “recent” has no stated duration, use the trailing 24 hours and give both UTC endpoints. For several requested pools, calculate each separately. Combine flows across pools only for the same asset on the same network and over the same interval.

Use source-grouped action counts and amounts directly. If raw pages overlap, reconcile only verified repeats using the event identity for that source. For a source split, sum action totals from adjacent half-open windows after aligning on-chain asset order. On Uniswap V3 use positive Mint/Burn to measure principal. Collect and zero-liquidity pokes have separate meanings. Count events even if the source reports only liquidity units, and leave unsupported token amounts unavailable. [Pool event sources](references/lp-event-sources.md)

When asked whether withdrawals accelerated, compare gross removals and net amounts for the same pool and assets with the preceding equal-length complete interval. For a trading decision, say how much of first-page volume the affected pool handled. Estimating the execution impact for a given order size requires a current quote or depth measurement. [Explicit reserve, depth, and migration requests](references/historical-reads.md)

## 4. Result Delivery

**Result.** Lead with the answer to the requested question. For venue distribution, name the leading pool and report its first-page share, top-three share and capture time. For LP flows, give the pool, UTC interval, asset order and each asset’s additions, removals and net, alongside the event counts. State whether the net includes initial funding.

**Rationale.** Cite the source snapshots, pool ID and counts of pools or events used. Identify multi-asset volumes, unknown fields or uncovered intervals where they affect the conclusion. For explicitly requested historical diagnostics, include the valuation basis, dated states or traced transactions as appropriate.

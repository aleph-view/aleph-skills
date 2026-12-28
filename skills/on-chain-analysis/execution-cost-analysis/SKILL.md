---
name: execution-cost-analysis
description: Estimate swap output and fees with KyberSwap on EVM or Jupiter on Solana,
  compare historical Uniswap routes at one block, or reconcile the fill, fees and
  slippage of a submitted trade.
metadata:
  id: skill:execution-cost-analysis
  version: 1.4.1
  category: On-chain Analysis
---

# Execution Cost Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Answer how much a given input can buy, which of the specified routes would have paid more at a past cutoff, or what the trader actually paid and received. Give the directed pair, order size, output and fee basis for the requested operation.

### Applicability and Scope

For “What would 10,000 USDC buy now?” request a KyberSwap exact-input route on EVM or a Jupiter exact-input quote on Solana. Use a historical state replay when the user asks about a past market or named pools at a block. A transaction hash/signature selects mined EVM or finalized Solana settlement review. Current indicative quotes cover Solana mainnet and the EVM networks listed in the KyberSwap dataset. Historical Uniswap v2/v3 simulations and direct EVM settlement support Ethereum, Base, Arbitrum One, BNB Smart Chain and Avalanche C-Chain, subject to RPC access. Solana settlement covers a direct PumpSwap leg with an attributable wallet.

### Research Subject

One quote concerns one network, direction, exact raw input, route and observation time. One settlement concerns an identified wallet and transaction on that network. A multi-hop path reuses the exact raw output of each preceding hop. Keep full contract addresses or mints and their verified decimal scales.

### Input Parameters

- **Current quote.** Choose the chain, the sold and received addresses or mints, and a positive `amount_in_raw` decimal string. Convert human units using verified input decimals. A USD budget also needs a fresh input/USD price. Pass `network` only to the EVM dataset. KyberSwap uses `0xEeeeeEeeeEeEeeEeEeEeeEEEeeeeEeeeeeeeEEeE` for the native asset. Jupiter uses `So11111111111111111111111111111111111111112` for SOL. Both requests use only the pair and size on the selected chain.
- **Replay.** Supply finalized block or UTC cutoff, chain, input and output ERC-20 addresses, canonical v2/v3 pools and exact token or USD size. USD sizing requires a block-specific input/USD feed. Identify v3 fee tiers and any path order. Select the last finalized block at or before a supplied UTC cutoff.
- **Settlement.** For EVM supply the hash and identified pool, pair and block, using the receipt to resolve inclusion if needed. The wallet defaults to the transaction sender. Solana needs signature, pool, wallet and ordered mints. For realized slippage supply the original submission quote with expected wallet output, timestamps and exact order identity. The [historical workflow](references/historical-execution.md) gives script arguments and submission-record fields.

### Capability Limits

A price response measures indicative output at its captured time. Actual proceeds require settlement evidence. A pool replay measures a specified route and size before network and external charges. Fee-inclusive price impact, minimum-output tolerance and realized slippage use different denominators. A pool swap can be observable when wallet attribution fails. Routed or partial fills need evidence linking the rest of the order.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:quotes:evm_exact_input` | Live EVM Swap Quote | KyberSwap public V1 `GET /routes` returns expected output, route and gas estimate. | `network`, `token_in`, `token_out`, `amount_in_raw` | One exact-input EVM route at observation time. |
| `onchain:quotes:solana_exact_input` | Live Solana Swap Quote | Jupiter Swap V2 `GET /order` returns expected output, route and any reported threshold, fees and impact. | `token_in`, `token_out`, `amount_in_raw` | One exact-input Solana quote at observation time. |

Load the selected `data:` resource for its input schema and network coverage. Use `query_data(method="rest", dataset_id=<data ID>, params=<parameters>, presentation="saved")` and supply a UUID `request_id` for billed reads.

- For 10,000 USDC to WETH on Ethereum, use `data:onchain:quotes:evm_exact_input` with `{"network":"ethereum","token_in":"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","token_out":"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2","amount_in_raw":"10000000000"}`. [KyberSwap routes](https://docs.kyberswap.com/developer-guide/aggregator-api/aggregator-api-specification/evm-swaps)
- For 1 SOL to USDC on Solana, use `data:onchain:quotes:solana_exact_input` with `{"token_in":"So11111111111111111111111111111111111111112","token_out":"EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v","amount_in_raw":"1000000000"}`. Omit the taker to request a quote only. [Jupiter Get Order](https://developers.jup.ag/docs/api-reference/swap/order)

Read `result.quotes[0]` and cite its provider and `observed_at`. If the provider returns no route or limits the request, report the quote as unavailable for that size and observation. A saved quote applies to its recorded time and size.

For a local quote, submit the same parameters with `aleph data query --save-dir results @request.json`. Pass the returned snapshot path to `aleph skill run execution-cost-analysis quote_summary.py <path>`. The summary reports indicative raw amounts, observation time and available cost fields. For a native KyberSwap or Jupiter JSON export, pass its path with `--provider KyberSwap` or `--provider Jupiter`, the original `--params` JSON and `--observed-at` timestamp. External observations retain their source and use no Aleph Points.

For a historical simulation or settlement use the selected chain below. Load its `data:` resource, then call `query_data` with the script-prepared REST parameters, the dataset ID prefixed with `data:` and `presentation="saved"`. Read `result.calls[].return_data`, `result.blocks[].block`, `result.receipts[].receipt` or `result.transactions[]`.

| ID | name | description | input | grain |
|---|---|---|---|---|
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
| `solana.get_transaction` | Solana getTransaction | Reads finalized instructions, token balances and charged fee. | `signature` is the submitted transaction signature. | One finalized transaction. |

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Quoted output, minimum and route | `quotes[].amount_out_raw`, `.route`, `.observed_at` and Jupiter’s `.min_out_raw`, `.slippage_bps` | Output-token base units. KyberSwap returns groups of hops and omits the minimum. Jupiter can report a minimum output at the router’s tolerance. |
| Native | Estimated fee components | KyberSwap `gas_units`, `gas_usd`, `l1_fee_usd`, `extra_fee`. Jupiter `fee_bps`, `fee_mint`, `platform_fee`, `signature_fee_lamports`, `priority_fee_lamports`, `rent_fee_lamports`. | Show gas separately from quoted output. Report Jupiter trading fees once. Zero wallet-dependent charges in a no-taker quote leave the eventual network cost unknown. |
| Derived | Exact input from a USD budget | `floor(USD budget / input price in USD × 10^input_decimals)` | Raw input. For replay decode decimals and latestRoundData.answer from `calls[].return_data` at the pinned block and check round age. |
| Derived | Effective execution price | `(amount_out_raw / 10^out_decimals) / (amount_in_raw / 10^in_decimals)`, using quote fields or reconciled wallet amounts | Output units per input unit. Use the same direction across alternatives. |
| Derived | Historical size impact and fee-inclusive shortfall | Let I = exact raw input, O = quoted raw output, M = pre-fee marginal raw output per raw input, f = fee in millionths / 1,000,000. Size impact = `10,000 × (1 − O/(I × M × (1−f)))`. Fee-inclusive shortfall = `10,000 × (1 − O/(I × M))`. | Basis points against each pool's own marginal output. M uses oriented v2 reserves or the v3 sqrtPriceX96 from `calls[].return_data`. |
| Native | Direct PumpSwap sell minimum | Verified `SellEvent.min_quote_amount_out` inside `transactions[].meta.innerInstructions`. The settlement script exposes `min_quote_amount_out_raw`. | Output mint atomic units. This is the sell order’s enforced floor. Recovering the submitted tolerance in bps or realized slippage also requires its original expected output. |
| Derived | Wallet fill and realized slippage | Match a verified Swap to both wallet transfers in `receipts[].receipt.logs` or match the PumpSwap event to `transactions[].meta.innerInstructions` and required wallet deltas. For a comparable original quote use `10,000 × (1 − actual_out_raw / submitted_quote.amount_out_raw)`. | Actual paid/received in raw units and signed bps. A positive result means less output, a negative result means price improvement. |
| Derived | Realized network fee | EVM execution = `int(receipt.gasUsed) × int(receipt.effectiveGasPrice)`, plus separately applicable L1 or blob charges. Solana uses `transactions[].meta.fee`. | Wei or lamports per whole transaction. Report the payer and identify an attributable priority component within the total. |

> **Note** Verify decimals before converting base units. EVM hex quantities require base-16 decoding. A reported fee of zero, an unknown fee and an embedded fee have different effects on an all-in estimate. Only measure slippage for matching network, wallet, direction and filled size with a traceable quote preceding submission. Label an independent model-to-fill comparison as a replay.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:execution-cost-analysis/scripts/quote_summary.py` | Summarize a live Aleph quote or a timestamped quote-only provider export. |
| `script:execution-cost-analysis/scripts/execution.py` | Prepare block-pinned v2/v3 reads, compare sized pool outputs, or reconcile an EVM receipt. |
| `script:execution-cost-analysis/scripts/routes.py` | Compare supplied direct and multi-hop paths on equal raw size, currencies, chain and block hash. |
| `script:execution-cost-analysis/scripts/solana_fill.py` | Prepare a finalized transaction lookup and reconcile a direct PumpSwap leg, its network fee and any matching submission quote. |

> **Note** The live quote row can be read directly. For historical reads use `run_python(script_path=<script ID>, args=[...])` to prepare requests. Pass the first saved snapshot ID from `query_data(..., presentation="saved")` as `result_id` to `run_python(script_path=<script ID>, result_id=<snapshot ID>, args=[...])`. For multiple EVM receipts add `--receipt-ids` as a JSON array, preserving the same scope. [Historical routes and fill reconciliation](references/historical-execution.md)

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Current quote | What would this trade return now? | Use the router's timestamped expected output, minimum, fee fields and venue weights for this exact amount. Check whether the returned legs satisfy any named venue or pool constraint. | A route can split across venues. Undisclosed pool addresses, fees or numeric impact remain unknown. |
| Historical pool or path ranking | Which specified route would have returned more? | Rank available raw outputs for identical input, direction and pinned block. For multiple hops, each exact output becomes the next input. Show local impact against the relevant pool's pre-trade price. | Largest measured output wins before gas. An absent quote leaves that route unranked. Fee-inclusive impact comparisons across pools require a shared benchmark. |
| Fill and fee reconciliation | What settled, and who paid? | Match verified on-chain assets and amounts to the wallet, then report paid/received and transaction-wide fee. A Token-2022 leg requires matching pre/post wallet balance changes. | A revert can still consume gas. A pool event within a routed transaction can describe one leg while full-order proceeds remain open. |
| Original-quote comparison | Was execution worse than the quote the trader saw? | Match a dated submission record to the actual filled size, wallet, assets and transaction. Report signed slippage and whether the route changed. | A positive shortfall establishes less output than quoted. Market movement, taxes or MEV need evidence of their own. |

## 4. Result Delivery

**Result.** State whether the number is a current quote, a pinned replay or a measured fill. Give the exact input, output, route, fee payer and known costs in their own units as applicable. Rank only comparable measured alternatives and state whether gas is included.

**Rationale.** Cite full receipt IDs, observation UTC time or inclusion block/slot, transaction identifier, token scales, route basis and the original quote reference for realized slippage. Identify missing charges or mismatched order evidence next to the affected number.

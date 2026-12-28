---
name: smart-money-wallet-discovery
description: Discover token traders with positive reported realized profit on a ranked
  wallet page. Compare their purchases, open profit and concentration before adding
  addresses to a watchlist.
metadata:
  id: skill:smart-money-wallet-discovery
  version: 2.1.0
  category: Wallet Analytics
---

# Smart Money Wallet Discovery

## 1. Definition

### Core Capability and Objective

Which public addresses have positive reported realized profit on this token? How much of the selected group's reported buying is attributable to its largest buyer?

### Applicability and Scope

Use one token trader ranking to build a research watchlist. Avoid inferring a repeatable trading edge, an owner's identity or a probability of success. A realized profit ranking cannot establish the number of distinct swaps.

### Research Subject

One chain, full token address and exact trader address at retrieval. Preserve Solana case and normalize the hexadecimal case of EVM addresses. Do not combine separate addresses or deployments.

### Input Parameters

Select a supported chain and a verified contract or mint. The script supports Solana, Ethereum, Base, BSC and Arbitrum. The default sample is 20 traders ranked by realized profit. Choose another limit from 1 through 50 before reading the page.

### Capability Limits

The source excludes stablecoins, wrapped native tokens and older contracts beyond its coverage. A blank or denied result cannot establish that no traders exist. Statistics have no verified common start time. Never label a wallet skilled on the basis of one successful asset.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:trades_liquidity_events:top_traders` | Top Token Traders | Reported purchases, sales and profit by address | chain, token_address, order_by=profit, limit | One ranked address for one token |

Use `search_datasets` and `load_resource` with `data:onchain:trades_liquidity_events:top_traders`. Reuse a compatible saved result. Before a new read, check current cost, coverage and available Points. Call `query_data` with method `rest`, presentation `saved` and a new request UUID. Reuse the UUID and original arguments for an uncertain delivery. Inspect all of `result.traders` using `read_result`. This is a bounded ranking with no next page.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Realized profit | realized_profit_usd | Reported USD on closed positions |
| Native | Open profit | unrealized_profit_usd | Reported USD on open positions |
| Native | Purchases | bought_usd | Reported buy volume in USD |
| Derived | Watchlist | Distinct wallet_address rows with realized_profit_usd above zero | Selected addresses |
| Derived | Largest purchase share | 100 times the largest selected purchase volume divided by total selected purchases | Percent within the selected sample |

> **Note** Missing realized profit excludes a row from the positive subset and is counted separately. Missing purchase volume for any selected address or a zero denominator leaves concentration unknown. Reject duplicate wallet identities. Keep the original row number when sorting the positive subset by realized profit. A negative open result can offset a positive realized result.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:smart-money-wallet-discovery/scripts/screen.py` | Validate the token and ranking, then select positive realized results and measure purchase concentration. |

> **Note** Call `run_python` with the above `script_path`, the ranking `result_id`, `presentation="saved"` and `args=["--chain","solana","--token","<full mint>"]` after replacing both values. Inspect `result.stdout`. For local replay use `aleph skill run smart-money-wallet-discovery screen.py <saved-file> --chain solana --token <mint>` with the original receipt filename.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Screen addresses | Who merits further review? | Compare realized profit with zero and retain source ranks. | Report the number eligible, unreported and nonpositive. A ranking selected for profit has selection bias. |
| Check open risk | Could open losses change the reading? | Show realized and unrealized USD separately for each selected trader. | Preserve unknown open results. A positive closed profit may coexist with a loss elsewhere. |
| Check concentration | Does one address dominate buying? | Measure the largest share against the selected total. | A high share limits how representative the other traders are. It cannot indicate coordinated action. |

## 4. Result Delivery

**Result.** Give the chain, contract, retrieval time, sample size, selected count, leading addresses and largest purchase share. Include unknowns explicitly.

**Rationale.** Provide the saved ID, ordering, selection rule, amounts, denominator and missing fields. Preserve exact addresses privately for a later watchlist review. No conclusion about a wider population follows from this sample.

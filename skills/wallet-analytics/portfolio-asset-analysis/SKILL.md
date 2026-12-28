---
name: portfolio-asset-analysis
description: Rank a wallet's observed token balances by USD value on one EVM network,
  check native and contract units, quantify missing prices and explain the coverage
  of the priced subtotal.
metadata:
  id: skill:portfolio-asset-analysis
  version: 1.2.1
  category: Wallet Analytics
---

# Portfolio Asset Analysis

## 1. Definition

### Core Capability and Objective

Which positions account for most of a wallet's priced holdings, and how many reported positions lack a price? Keep quantities, quoted values and coverage distinct.

### Applicability and Scope

Use a user-selected EVM wallet and network. A public address establishes the observation scope only. Do not infer ownership from a label, a funding link or an identical address on another network. No signature or control of funds is needed.

### Research Subject

One balance per network, wallet and native asset or full token contract at the reported network update. Distinguish a token from its wrapper. Never add reserves backing a receipt token to that token's value.

### Input Parameters

Supply `--network ID` and `--owner ADDRESS` using the original request. Default to the reported update in `networks[].last_updated_at`. Use `--as-of UTC` for an exact source-time check. Preserve explicit page size and any requested filters. If the user wants a historical date, require a saved observation at that date.

### Capability Limits

A page can omit smaller positions and tokens without quotes. The count without a price applies only to returned rows. Even a complete set of token pages leaves protocol claims, liens, borrowing, pending rewards, liquidity and restrictions unresolved. Withhold net asset value and spendable balance.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:wallets:balances` | Token Balances by Wallet Address | Wallet balances, USD marks and network update time | address, networks, page, per_page and sort | One native or token position per wallet and network |

Use `search_datasets` and `load_resource` with `data:onchain:wallets:balances` to inspect coverage and price. Reuse a matching saved page. For a new authorized read use `query_data` with method `rest`, presentation `saved`, one EVM address, a single network such as `eth`, and the requested page. Start with page 1 sorted by `value_usd_desc` for leading positions.

Read the complete document with `read_result`. A saved-result continuation differs from a new upstream page. Preserve the original request, including any filters and page size, since receipt defaults may differ. The script checks the wallet, network, update time, duplicate assets and raw scaling. Use one page per run. Never combine separately refreshed pages as a single frozen inventory.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Units | balances[].balance and balance_raw scaled by 10 to the power of minus decimals | Tokens, preserving exact decimal units |
| Native | Price and value | balances[].price_usd and value_usd | USD per token and reported USD per holding |
| Derived | Priced subtotal | Sum of reported value_usd for returned rows with both price and value | USD on this page only |
| Derived | Position weight | 100 × position value / positive priced subtotal | Percent of priced page value |
| Derived | Top-three share | 100 × sum of the largest three observed priced values / priced subtotal | Percent, using all priced rows if fewer than three |
| Derived | Missing-price rate | 100 × rows without price_usd / all received positions | Percent of rows, independent of missing USD values |
| Native | Matching totals | summary[].total_holdings and total_value_usd | Reported counts and USD for the selected network and filters across pages |

> **Note** Keep actual zeros. A missing amount, empty page or zero denominator cannot justify a zero rate. Preserve the difference between reported USD value and quantity times quoted price. Display precision or asynchronous marks can cause discrepancies. Investigate material differences before relying on the values.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:portfolio-asset-analysis/scripts/positions.py` | Check identifiers, dates and units, rank the observed priced positions, and count missing quotes. |

> **Note** Use `run_python` with this `script_path`, the saved `result_id` and args `["--network","eth","--owner","<wallet>"]`. Locally use `aleph skill run portfolio-asset-analysis positions.py results/<result_id>.json --network eth --owner <wallet>`. Replace placeholders with the saved ID and full address. Monetary outputs use decimal strings.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Concentration | Which positions dominate? | Compare individual weights and top-three share against the same positive page subtotal | Price sorting can overrepresent high-value holdings. State page size and network. |
| Valuation check | Do quoted values reconcile to quantities? | Compare raw and displayed units first, then reported USD with the product of price and units | Investigate scale conflicts and residuals. A stablecoin label supplies no market quote. |
| Coverage | Which holdings lack marks? | Count absent prices and absent values separately. Compare received rows to matching holdings. | Missing quotes or incomplete paging leave full-wallet coverage unknown. Never add a summary to its constituent rows. |

## 4. Result Delivery

**Result.** Give the wallet, network, source time, largest assets, page subtotal, position weights, missing-price rate and returned versus matching counts.

**Rationale.** Show receipt ID, original filters, asset identifiers, quantities, prices, denominator and residuals. Identify omitted pages and unsupported liabilities before making a portfolio-wide claim.

---
name: portfolio-risk-analysis
description: Stress a dated wallet's priced token holdings under specified price shocks.
  Quantify signed USD impacts and concentration while separating native assets from
  wrappers and unpriced positions.
metadata:
  id: skill:portfolio-risk-analysis
  version: 1.2.1
  category: Wallet Analytics
---

# Portfolio Risk Analysis

## 1. Definition

### Core Capability and Objective

How much would the observed priced balance change under a specified price move? Identify which exposures cause the loss and how the denominator affects the percentage.

### Applicability and Scope

Use for a static sensitivity on one dated EVM wallet page, such as a 10% decline in native ETH with other prices held flat. A public address defines a scope. Never infer ownership or request signing authority.

### Research Subject

One wallet, one network, one balance page and one set of price assumptions. Match a native position by `token_type=native` on the specified network. Match an issued token by full address. A ticker alone cannot identify a holding or establish that two prices move together.

### Input Parameters

Set `--member NETWORK:ADDRESS`. The reported network update is the default cutoff. Pass `--as-of UTC` for an exact timestamp. Set `--shocks` to a JSON object mapping `native` or full contract addresses to decimal fraction strings of at least −1. A value of `"-0.10"` means a ten percent fall. Specify every priced asset or add `--others-flat` to assign zero to all remaining priced rows.

### Capability Limits

Keep quantities fixed and change only the specified prices. The result covers the received priced positions. Debt, collateral, locks, hedges, wrapper conversion, liquidation thresholds, slippage and omitted holdings can change actual exposure. This analysis cannot establish complete risk, net asset value or liquidation timing.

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
| Native | Exposure | balances[].value_usd where price_usd and value_usd are present | Reported USD for one position |
| Native | Cutoff | networks[].last_updated_at | Dated network snapshot |
| Derived | Base | Sum of priced position values on the page | USD, must be positive |
| Derived | Position impact | Exposure × signed fractional shock | USD change at fixed quantities |
| Derived | Page impact | Sum of signed position impacts | USD change and 100 × change / base in percent |
| Derived | Stressed subtotal | Base plus page impact | USD after the specified shocks |
| Derived | Concentration | HHI = sum of squared position values divided by the square of the base | Index from zero to one using only priced page positions |

> **Note** Never substitute a missing shock, unpriced exposure or absent asset with zero. Explicit flat assumptions apply only to observed priced holdings. Keep summary totals separate from the page subtotal. Check quantities and quoted prices against reported values before interpreting sensitivity.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:portfolio-risk-analysis/scripts/stress.py` | Apply explicit shocks to the selected priced positions, reject missing targets and report signed impact and concentration. |

> **Note** Use `run_python` with this `script_path`, the saved `result_id` and args `["--member","eth:<wallet>","--shocks","{\"native\":\"-0.10\"}","--others-flat"]` for a native ETH stress. Locally use `aleph skill run portfolio-risk-analysis stress.py results/<result_id>.json --member eth:<wallet> --shocks '{"native":"-0.10"}' --others-flat` with the actual ID and full address. Decimal values are strings.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Single risk | How large is a native or token-specific shock? | Compare the selected position's share of the base with its shock and signed impact | A 10% decline on a 30% position reduces the page by 3% with other marks held flat. Exposure outside the page remains unknown. |
| Multiple risks | Which asset contributes most? | Compare signed impacts against a single base, preserving every shocked contract | Positive and negative impacts can offset. Do not map a wrapper to an underlying or a peg to a fixed price without explicit assumptions. |
| Concentration | How dispersed is this page? | Inspect position weights, HHI, row omissions and reported matching counts | A page selected by value can look highly concentrated. Correlations and available exit capacity require separate evidence. |

## 4. Result Delivery

**Result.** Give the dated page subtotal, shocked assets, assumptions for other assets, signed USD and percentage change, and stressed page subtotal. State omitted positions and unchecked liabilities.

**Rationale.** List the wallet, network, receipt ID, exact asset keys, source time, priced denominator, coverage and shock vector. Explain why the result is conditional and how an unobserved hedge or debt could change it.

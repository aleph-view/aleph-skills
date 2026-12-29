---
name: stablecoin-exit-stress
description: Decompose a dollar stablecoin’s secondary exit discount across three
  increasing sizes with independent token marks and estimated gas.
metadata:
  id: skill:stablecoin-exit-stress
  version: 1.0.0
  category: On-chain Analysis
---

# Stablecoin Exit Stress

## 1. Definition

### Core Capability and Objective

How does a stablecoin exit haircut change across three sizes after estimated gas?

Decompose a dollar stablecoin’s secondary exit discount across three increasing sizes with independent token marks and estimated gas.

### Applicability and Scope

How much of an observed exit discount reflects the peg, route and gas at each size? Gas can dominate smaller amounts.

### Research Subject

One confirmed fixed-dollar input and one output token on Ethereum, full contracts and verified decimals. Use a one-dollar par assumption and one capture cutoff.

### Input Parameters

Supply `--token-in ADDRESS --token-out ADDRESS --in-decimals N --out-decimals N --sizes RAW,RAW,RAW [--max-age 120]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

An indicative route cannot establish a guaranteed fill, access to primary redemption, bank liquidity or issuer solvency. Do not request any transaction or signature.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.price.token_prices` | Coin Price by Token Addresses | USD prices and update timestamps | id=ethereum, contract_addresses, vs_currencies=usd, include_last_updated_at=true | Token contract and quote currency |
| `onchain:quotes:evm_exact_input` | Live EVM Swap Quote | Estimated output and gas | network=ethereum, token_in, token_out, amount_in_raw | Single route observation |

First obtain both independent USD prices in input-output order with last update enabled. Then obtain one read-only exact-input quote per strictly increasing raw amount, smallest first. Check provider timestamps, direction and gas. Reconcile every split and intermediate leg to the quoted raw amounts. Withhold results for an abbreviated route or unresolved differences. Require all marks within the selected seconds of cutoff. Exclude extra fees and unresolved fee settings.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | prices[].price, last_updated_at and quotes[].amount_out_raw, gas_usd, provider_timestamp | Independent USD marks, quoted raw units and network cost |
| Derived | Loss bridge | Par minus marked input, marked input minus gross output, and gas | USD components. Scale both raw amounts first |
| Derived | Discount | 10,000 × (par − gross output + gas) / par | Basis points. Compare largest with smallest |

> **Note** A quote alone cannot diagnose redemption stress. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:stablecoin-exit-stress/scripts/analyze.py` | Decompose a dollar stablecoin’s secondary exit discount across three increasing sizes with independent token marks and estimated gas. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run stablecoin-exit-stress analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Exit stress | How does the discount scale? | Compare gas-adjusted proceeds for the same pair at three sizes | Gas can dominate smaller amounts |
| Attribution | Is it a peg deviation or a route effect? | Separate market marks from quoted conversion loss | A quote alone cannot diagnose redemption stress |

## 4. Result Delivery

**Result.** Report each input size, gross output USD, three components, gas-adjusted value and discount. Name both contracts and the price clock.

**Rationale.** Compare gas-adjusted proceeds for the same pair at three sizes. Separate market marks from quoted conversion loss. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

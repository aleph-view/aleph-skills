---
name: leveraged-yield-break-even-analysis
description: Estimate annual net carry and break-even borrowing costs on a finite
  same-asset lending loop. Stress a rate increase and the loss of rewards.
metadata:
  id: skill:leveraged-yield-break-even-analysis
  version: 1.0.0
  category: DeFi Protocols
---

# Leveraged Yield Break-Even Analysis

## 1. Definition

### Core Capability and Objective

What borrow rate wipes out the yield on this same-asset lending loop?

Estimate annual net carry and break-even borrowing costs on a finite same-asset lending loop. Stress a rate increase and the loss of rewards.

### Applicability and Scope

Does the leverage loop still earn positive carry after rewards end and rates rise? A positive gross supply rate alone cannot establish positive net carry.

### Research Subject

One standard Ethereum Aave V3 reserve with compatible accounting and one verified data provider. Use a simple annual rate snapshot and finite layers.

### Input Parameters

Supply `height, asset, provider, profile, seed_raw, loops, reborrow_bps, reward_bps, borrow_shock_bps, annual_cost_bps` and deployment proof. Each proof needs a reviewed HTTPS `source` and the upper observation bound `known_by`. Select AaveV3-virtual for virtual balances or AaveV3-cash-at-aToken only for verified legacy reserves. Choose 1 to 20 redeposits. Set annual reward on gross supply, additive borrow shock and annualized known costs on starting equity, all in nonnegative basis points. Specify zero explicitly.

Read configuration first. For an active, unfrozen reserve with zero base LTV, stop after the header and configuration. Supply only `mode=eligibility, height, provider, asset, source, known_by`. Return the constraint without any yield estimate. Other configurations require the complete scenario.

For a deployment independently verified to implement the [Aave V3.4 mandatory virtual accounting rule](https://github.com/aave-dao/aave-v3-origin/blob/main/docs/3.4/Aave-v3.4-features.md), choose `profile=AaveV3-always-virtual`. Supply an `accounting` object with the same provider, `rule=always-virtual`, this Aave source URL and known_by. Verify the deployed implementation at the analysis height before using this profile. A URL alone cannot verify contract code. Retain the explicit virtual flag read for a variable or uncertain version.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

### Capability Limits

Exclude unsupported liquidity accounting, isolation, special collateral modes and asset swaps. Variable rates, rounding, gas, omitted costs and later cap or risk changes can invalidate the scenario. No execution capacity is established.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Ordered transaction hashes and block clock | block as a hex height, full_transactions=false | One canonical block |
| `ethereum.eth_call` | Ethereum eth_call | Read-only ABI return bytes | transaction with to and input, block as a hex height | A fixed contract read |

After the header, call the provider with the asset address for getReserveConfigurationData (3e150141), getReserveData (35ea6a75), getReserveCaps (46fbe558) and getPaused (b55d9904). For virtual reserves read getIsVirtualAccActive (f7e14307) and getVirtualUnderlyingBalance (6fb07f96) on that provider with the same asset. For the mandatory profile omit only the deprecated constant flag and keep the virtual balance read. For the legacy profile instead read getReserveTokensAddresses (d2493b6c) and then balanceOf(aToken) on the asset with 70a08231. Confirm 10 and 12 word configuration and reserve layouts. Reject insufficient cash or caps, frozen or paused markets and excess LTV. Zero caps have no numerical limit.

Use finalized heights. For every read set transaction.to to the specified contract and transaction.input to 0x, the eight selector digits and any argument left padded to 64 hex digits. Decode the single calls[0].return_data as the fixed sequence of 32-byte words. Confirm the documented deployment, contract version, units and effective dates before selecting the ABI. Reject upgrades, ambiguous identities and unsupported layouts.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Reserve rates | calls[].return_data words 6 and 7 in getReserveData, plus configuration words 1 to 3 | Divide rates by 10^27 for annual fractions. Caps are whole tokens |
| Derived | Carry | Each next leg floors the prior leg times reborrow_bps divided by 10000. For gross deposits S, debt D and equity E, divide S times supply plus reward rates less D times borrow rate less costs by E | Simple annual percent on starting equity |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:leveraged-yield-break-even-analysis/scripts/analyze.py` | Estimate annual net carry and break-even borrowing costs on a finite same-asset lending loop. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run leveraged-yield-break-even-analysis analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Break-even rate | What borrow rate wipes out the yield on this same-asset lending loop? | Divide annual supply income and assumed rewards less costs by debt | Report a negative threshold when costs exceed income before borrowing |
| Reward stress | Does the leverage loop still earn positive carry after rewards end and rates rise? | Remove rewards first and then add the borrowing shock | A positive gross supply rate alone cannot establish positive net carry |

## 4. Result Delivery

**Result.** Give every layer, gross exposure, debt, effective LTV, current rates and break-even rates with and without rewards. Show the stressed net result and unmodeled costs.

**Rationale.** A positive gross supply rate alone cannot establish positive net carry. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

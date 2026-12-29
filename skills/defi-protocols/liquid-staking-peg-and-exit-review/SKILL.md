---
name: liquid-staking-peg-and-exit-review
description: Track the discount of fixed-size wstETH exit quotes to the nominal stETH
  conversion. Show withdrawal waiting costs separately.
metadata:
  id: skill:liquid-staking-peg-and-exit-review
  version: 1.0.0
  category: DeFi Protocols
---

# Liquid Staking Peg and Exit Review

## 1. Definition

### Core Capability and Objective

Has the wstETH exit discount widened for the same size on Ethereum?

Track the discount of fixed-size wstETH exit quotes to the nominal stETH conversion. Show withdrawal waiting costs separately.

### Applicability and Scope

How much of the secondary market gap could a withdrawal waiting cost explain? An assumed wait cannot establish the actual queue time.

### Research Subject

Two non-overlapping Ethereum quote observations for equal wstETH input and WETH output, each matched to an earlier or simultaneous conversion block.

### Input Parameters

Supply `heights, amount_raw, wait_days, annual_cost_bps, haircut_bps`. Give two increasing block heights and a single wei-sized positive integer quantity. Model up to 365 days, an annual simple opportunity cost up to 10000 bps and a nominal haircut below 10000 bps. Set each explicitly.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

For a live quote comparison only, a latest header may be bound with its returned height and the matching per-observation hash in the optional `head_hashes` array. Supply the two entries in height order. Use null for a fixed height. Each live header must be within 30 seconds of capture. Pin conversion reads to the numeric heights. Flag live samples as provisional until independently finalized.

### Capability Limits

The model uses nominal one-to-one stETH and ETH units. Waiting and haircut are assumptions. Queue state, slashing, guarantee of redemption and actual fill prices remain unknown.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Ordered transaction hashes and block clock | block as a hex height, full_transactions=false | One canonical block |
| `ethereum.eth_call` | Ethereum eth_call | Read-only ABI return bytes | transaction with to and input, block as a hex height | A fixed contract read |
| `onchain:quotes:evm_exact_input` | Live EVM Swap Quote | Indicative route and gas | network=ethereum, token_in, token_out, amount_in_raw | One quote at one size |

Capture the quote while current. Confirm the preceding conversion block and its timestamp. Recheck finality before making a finalized statement. For each observation supply the header, getStETHByWstETH(amount_raw) with bb2952fc and one v1.1.0 route from `0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0` to `0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2`. Use a decimal string for amount_in_raw. Require provider creation after or at the block and receipt observation within 120 seconds of it. Reconcile every route leg and reject additional fee conflicts.

Prefer finalized heights. Identify any near-head exception explicitly. For every read set transaction.to to the specified contract and transaction.input to 0x, the eight selector digits and any argument left padded to 64 hex digits. Decode the single calls[0].return_data as the fixed sequence of 32-byte words. Confirm the documented deployment, contract version, units and effective dates before selecting the ABI. Reject upgrades, ambiguous identities and unsupported layouts.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Conversion and route | calls[].return_data and quotes[].amount_out_raw, provider_timestamp, observed_at, gas_usd | Both tokens have 18 decimals. Estimated gas remains in USD |
| Derived | Gross discount | 10000 times one minus WETH output divided by nominal stETH, with the ratio subtracted before scaling | Basis points before gas. Subtract haircut and annual cost times wait days divided by 365 for the scenario |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:liquid-staking-peg-and-exit-review/scripts/analyze.py` | Track the discount of fixed-size wstETH exit quotes to the nominal stETH conversion. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run liquid-staking-peg-and-exit-review analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Discount change | Has the wstETH exit discount widened for the same size on Ethereum? | Compare the later and earlier normalized discounts | A positive change means a wider quoted spread to nominal conversion |
| Wait scenario | How much of the secondary market gap could a withdrawal waiting cost explain? | Compare the gross gap with a stated waiting period and haircut | An assumed wait cannot establish the actual queue time |

## 4. Result Delivery

**Result.** Give both quote times and sizes, conversions, quotes, gross discounts, change in basis points, separate gas estimates and the wait-adjusted comparison.

**Rationale.** An assumed wait cannot establish the actual queue time. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

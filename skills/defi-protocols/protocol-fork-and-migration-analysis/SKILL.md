---
name: protocol-fork-and-migration-analysis
description: Bridge supply changes between two lending protocol versions on one chain.
  Separate offsetting version changes from family growth.
metadata:
  id: skill:protocol-fork-and-migration-analysis
  version: 1.0.0
  category: DeFi Protocols
---

# Protocol Fork and Migration Analysis

## 1. Definition

### Core Capability and Objective

Did the new protocol version grow while the old version shrank after the migration?

Bridge supply changes between two lending protocol versions on one chain. Separate offsetting version changes from family growth.

### Applicability and Scope

How much of the new version growth coincided with a decline in the old reserve? Even an exact offset cannot trace a specific depositor.

### Research Subject

Two documented versions of a protocol family on Ethereum, one underlying asset and two blocks around a verified migration milestone.

### Input Parameters

Supply `family, asset, decimals, heights, cutover, versions, distinct_reserves=true`. Give the two heights chronologically. For each version in old then new order provide `name, a_token` and version proof. Each proof needs a reviewed HTTPS `source` and the upper observation bound `known_by`. Verify the milestone, independent reserves and matching units from deployment records. Both receipt tokens must exist on both dates.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

### Capability Limits

Interest-bearing supply includes accrued income and can include recycled collateral. Two snapshots cannot identify actual migrations, unique capital, withdrawals or causation.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Ordered transaction hashes and block clock | block as a hex height, full_transactions=false | One canonical block |
| `ethereum.eth_call` | Ethereum eth_call | Read-only ABI return bytes | transaction with to and input, block as a hex height | A fixed contract read |

For each height save the block then two reads on the old receipt token followed by the same two on the new token. Read UNDERLYING_ASSET_ADDRESS() with b16a19de and totalSupply() with 18160ddd. Both versions must report the named underlying. Use only aTokens denominated in underlying units. The first block precedes cutover and the second includes or follows it.

Use finalized heights. For every read set transaction.to to the specified contract and transaction.input to 0x, the eight selector digits and any argument left padded to 64 hex digits. Decode the single calls[0].return_data as the fixed sequence of 32-byte words. Confirm the documented deployment, contract version, units and effective dates before selecting the ABI. Reject upgrades, ambiguous identities and unsupported layouts.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Supply | calls[].return_data from totalSupply divided by 10^decimals at blocks[].block.timestamp | Underlying token units |
| Derived | Supply bridge | Family change equals old change plus new change. Coincident units equal the smaller of positive old contraction and positive new expansion | Token units with no assumed transfer path |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:protocol-fork-and-migration-analysis/scripts/analyze.py` | Bridge supply changes between two lending protocol versions on one chain. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run protocol-fork-and-migration-analysis analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Family comparison | Did the new protocol version grow while the old version shrank after the migration? | Compute each version change separately and reconcile the sum | Positive family supply can coexist with substitution |
| Offset test | How much of the new version growth coincided with a decline in the old reserve? | Deduct coincident units from positive new growth | Even an exact offset cannot trace a specific depositor |

## 4. Result Delivery

**Result.** Give version identities, event and block times, both levels, deltas, coincident units and remaining growth. Preserve untraced movements.

**Rationale.** Even an exact offset cannot trace a specific depositor. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

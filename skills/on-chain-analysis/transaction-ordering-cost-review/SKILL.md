---
name: transaction-ordering-cost-review
description: Replay a settled constant-product swap with and without earlier swaps
  in its block. Measure the signed output difference in raw units.
metadata:
  id: skill:transaction-ordering-cost-review
  version: 1.0.0
  category: On-chain Analysis
---

# Transaction Ordering Cost Review

## 1. Definition

### Core Capability and Objective

How much less did this settled swap receive after earlier swaps in the same pool and block?

Replay a settled constant-product swap with and without earlier swaps in its block. Measure the signed output difference in raw units.

### Applicability and Scope

Can the observed reserves reproduce my fill at a 30 basis point fee? Unreconciled fee or state invalidates the comparison.

### Research Subject

One directional Ethereum V2 style pool leg keyed by pool address, block, transaction hash and absolute log index.

### Input Parameters

Supply `height`, `pool`, `transaction` and integer `log_index`. Use a confirmed single pool and verify the fee model. Identify the output side before converting units.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

### Capability Limits

The counterfactual fixes the input and fee. Token taxes, gas, routing, intentional manipulation, wallet proceeds and causal damages remain unresolved. Exclude flash swaps and liquidity changes.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Ordered transaction hashes and block clock | block as a hex height, full_transactions=false | One canonical block |
| `ethereum.eth_get_block_receipts` | Ethereum eth_getBlockReceipts | Ordered logs and transaction status | block at the same hex height | One transaction receipt |

Save the finalized block first, then every receipt at its height. Reconcile transactions, status, gas, receipt hashes and log positions. Walk through the target in chain order. Each pool Swap must immediately follow its own Sync. Reconstruct pre-swap reserves by subtracting inputs and adding outputs. Require linked states and exact replay of every observed leg. Stop for an earlier leg of the same transaction in the pool.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Pool state | blocks[].block.transactions and receipts[].receipt.logs[] with Sync reserve words and Swap input and output words | Raw token quantities in token0 and token1 order |
| Derived | Output shortfall | Q = floor(997 x R_out / (1000 R_in + 997 x)). Compute 10,000 times (Q_open minus observed output) divided by Q_open | Signed basis points at unchanged input x |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:transaction-ordering-cost-review/scripts/analyze.py` | Replay a settled constant-product swap with and without earlier swaps in its block. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run transaction-ordering-cost-review analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Ordering sensitivity | How much less did this settled swap receive after earlier swaps in the same pool and block? | Price the same input at the first recovered pre-swap state and the actual pre-fill state | A negative shortfall means the ordering improved output under this model |
| Model audit | Can the observed reserves reproduce my fill at a 30 basis point fee? | Check the observed output against integer arithmetic and each prior reserve transition | Unreconciled fee or state invalidates the comparison |

## 4. Result Delivery

**Result.** Give the prior legs, opening, pre-fill and post-fill reserves, observed and alternative outputs, shortfall and model residual. State what remains unattributed.

**Rationale.** Unreconciled fee or state invalidates the comparison. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

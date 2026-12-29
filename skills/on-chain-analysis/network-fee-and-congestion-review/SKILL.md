---
name: network-fee-and-congestion-review
description: Reconcile Ethereum execution fees and distinguish the rate effect from
  gas consumption, utilization and failed transactions.
metadata:
  id: skill:network-fee-and-congestion-review
  version: 1.0.0
  category: On-chain Analysis
---

# Network Fee and Congestion Review

## 1. Definition

### Core Capability and Objective

How much of the change in Ethereum execution fees came from the gas price and how much from gas used per transaction?

Reconcile Ethereum execution fees and distinguish the rate effect from gas consumption, utilization and failed transactions.

### Applicability and Scope

Did greater gas use per transaction explain a jump in mean fees even if the rate was stable? The usage effect uses the later gas price, so it includes the interaction.

### Research Subject

Two adjacent ranges of equal block count. Use explicit canonical heights, complete blocks and matching receipts for every included transaction.

### Input Parameters

Supply `--first HEIGHT [--blocks 1]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

This covers execution gas including failed transactions. Blob charges and pending demand are excluded. Greater utilization can accompany higher fees without proving congestion caused them.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Block header and transaction hashes | block, full_transactions=false | Ethereum block |
| `ethereum.eth_get_block_receipts` | Ethereum eth_getBlockReceipts | Gas use, execution price, status and index | block | Included transaction |

For each height in ascending order request the block with transaction hashes, then the full set of receipts using the same lowercase hex height. Use one to 24 blocks per range. Match hash and index, check the parent link, and reconcile receipt gas to block gasUsed.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | blocks[].block.gasUsed, gasLimit and receipts[].receipt.gasUsed, effectiveGasPrice, status, type | Gas units, wei per gas and execution outcome |
| Derived | Weighted rate and usage | Sum of gas × price / total gas and total gas / count | Wei per gas and gas per transaction |
| Derived | Mean fee bridge | Rate change × old usage plus usage change × new rate | Wei per transaction |
| Derived | Utilization and failure | 100 × total gas / summed limits and 100 × failed / all transactions | Percent of block capacity and of transactions |

> **Note** More complex transactions can raise mean fees on their own. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:network-fee-and-congestion-review/scripts/analyze.py` | Reconcile Ethereum execution fees and distinguish the rate effect from gas consumption, utilization and failed transactions. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run network-fee-and-congestion-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Cost decomposition | Which component changed? | Calculate the rate effect first at fixed usage | The usage effect uses the later gas price, so it includes the interaction |
| Congestion check | Did competition also rise? | Compare utilization, type mix and failure shares | More complex transactions can raise mean fees on their own |

## 4. Result Delivery

**Result.** Report block boundaries, exact execution wei, both mean fees, contributions and utilization changes. Flag empty ranges and missing receipts.

**Rationale.** Calculate the rate effect first at fixed usage. Compare utilization, type mix and failure shares. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

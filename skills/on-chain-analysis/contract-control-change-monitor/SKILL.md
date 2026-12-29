---
name: contract-control-change-monitor
description: Reconcile ERC-1967 proxy implementation and admin changes against ordered
  events between two Ethereum heights.
metadata:
  id: skill:contract-control-change-monitor
  version: 1.0.0
  category: On-chain Analysis
---

# Contract Control Change Monitor

## 1. Definition

### Core Capability and Objective

Which proxy admin and implementation changes are confirmed by events between two blocks?

Reconcile ERC-1967 proxy implementation and admin changes against ordered events between two Ethereum heights.

### Applicability and Scope

Did an admin change coincide with a proxy implementation upgrade? A different implementation alone says nothing about a new admin.

### Research Subject

One independently confirmed proxy using both standard nonzero slots. Use two finalized heights and the exact proxy address. Exclude beacons and ambiguous proxy patterns.

### Input Parameters

Supply `--proxy ADDRESS --start HEIGHT --end HEIGHT`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Slot endpoints and events do not prove log completeness or effective capabilities. Zero or unrecognized slot values, unknown proxy layouts, off-chain signers, governance controls and delegated permissions require separate evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_storage_at` | Ethereum eth_getStorageAt | Storage word at one height | address, storage_slot, block | One proxy slot |
| `ethereum.eth_get_logs` | Ethereum eth_getLogs | Change events in block order | filter with address, fromBlock, toBlock | Emitted log |

Load the two ERC-1967 slots in implementation then admin order at the starting height and again at the ending height. Use the full hex slots in the script. Supply all proxy logs from start + 1 through end inclusive without a topic restriction. Use a short supported range and reject partial responses. Match the standard event signatures and check the prior admin on each event.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | storage[].value, logs[].log.topics, data, blockNumber and logIndex | ABI words and chain order |
| Derived | Change sequence | Apply Upgraded and AdminChanged events in ascending block and log order | Role-specific old and new addresses |
| Derived | Reconciliation | Compare replayed pair with both closing slot values | Require exact equality and no removed events |

> **Note** Returning to the original slot can hide an intervening change. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:contract-control-change-monitor/scripts/analyze.py` | Reconcile ERC-1967 proxy implementation and admin changes against ordered events between two Ethereum heights. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run contract-control-change-monitor analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Control review | Did the admin change? | Decode prior and next admin addresses from event data | A different implementation alone says nothing about a new admin |
| Upgrade review | Was a change reversed? | Retain each indexed implementation event and compare endpoints | Returning to the original slot can hide an intervening change |

## 4. Result Delivery

**Result.** Report the initial and final role pairs, ordered changes and transaction hashes. Distinguish role addresses from people or organizations.

**Rationale.** Decode prior and next admin addresses from event data. Retain each indexed implementation event and compare endpoints. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

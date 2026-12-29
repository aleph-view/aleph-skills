---
name: network-liveness-and-finality-monitor
description: Check observed Ethereum head progression, tip age and finalized lag at
  one data source.
metadata:
  id: skill:network-liveness-and-finality-monitor
  version: 1.0.0
  category: On-chain Analysis
---

# Network Liveness and Finality Monitor

## 1. Definition

### Core Capability and Objective

Is the observed Ethereum chain head progressing and how far behind is finality?

Check observed Ethereum head progression, tip age and finalized lag at one data source.

### Applicability and Scope

Did the node return a stale tip or a newly linked block? A repeated hash is a single-source observation.

### Research Subject

Two successive latest observations and a nearby finalized read. Set a freshness tolerance in seconds based on the use case.

### Input Parameters

Supply `--max-age SECONDS [--max-skew 30]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

A delayed source or cached response can mimic a stall. Non-adjacent tips, conflicting hashes and clock inversions need separate investigation. One endpoint cannot confirm a chain outage or independently certify finality.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Block header and transaction hashes | block, full_transactions=false | Ethereum block |

Capture latest twice and finalized once in this order, with full_transactions=false. Supply distinct receipt IDs. Require adjacent linked blocks or exactly the same head, increasing capture times and a finality observation no later than the skew tolerance after the second head. The cutoff must be within that same tolerance of the final read.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | blocks[].block.number, hash, parentHash, timestamp and saved_at | Hex block fields and UTC observation time |
| Derived | Tip age | Second retrieval time minus second block timestamp | Seconds at the observation |
| Derived | Finality gap | Second latest minus finalized height and timestamp | Blocks and seconds by source tag |

> **Note** Finality lag and tip age answer different questions. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:network-liveness-and-finality-monitor/scripts/analyze.py` | Check observed Ethereum head progression, tip age and finalized lag at one data source. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run network-liveness-and-finality-monitor analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Progress | Did the head advance? | Validate parent link and compare heights within the capture interval | A repeated hash is a single-source observation |
| Lag | Is the observed tip older than allowed? | Compare age to the supplied maximum and report finalized lag separately | Finality lag and tip age answer different questions |

## 4. Result Delivery

**Result.** State the two heights, observation span, tip age, finality gap and any suspected delay. Require a second independent source before claiming a network event.

**Rationale.** Validate parent link and compare heights within the capture interval. Compare age to the supplied maximum and report finalized lag separately. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

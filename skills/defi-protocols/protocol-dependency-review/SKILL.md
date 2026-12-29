---
name: protocol-dependency-review
description: Find shared oracle dependencies in Ethereum market directories and check
  direct feed rounds at a pinned block. Separate configured backup addresses from
  confirmed use.
metadata:
  id: skill:protocol-dependency-review
  version: 1.0.0
  category: DeFi Protocols
---

# Protocol Dependency Review

## 1. Definition

### Core Capability and Objective

Which lending markets share the same oracle feed for this collateral?

Find shared oracle dependencies in Ethereum market directories and check direct feed rounds at a pinned block. Separate configured backup addresses from confirmed use.

### Applicability and Scope

Which market needs review first if an oracle round misses its heartbeat? A configured backup does not establish successful failover.

### Research Subject

A single Ethereum asset and at least two named markets with distinct verified Aave-compatible oracle contracts at one block.

### Input Parameters

Supply `asset, markets` with unique market names and distinct oracle addresses. For `mode=directory` give one frozen `revision` and no block or receipts. Each row needs `name, oracle, asset, listed_source, revision` and its own versioned source link. For the default pinned mode add `height`. For each market provide `name, oracle, direct_feed, interface, heartbeat_seconds` and deployment proof. Require interface AggregatorV3. Use a documented heartbeat by default. If only a screening limit is known, set each affected market's `threshold_basis=review_threshold` and supply the chosen seconds in the same input field. Report it as an analyst threshold and keep the official heartbeat unknown. Never infer a service breach from that screen. Each proof needs a reviewed HTTPS `source` and the upper observation bound `known_by`. Review the price denomination and the direct feed mapping for the pinned height.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

### Capability Limits

Directory evidence identifies a listed contract only. Block checks support documented direct feeds. Adapters, hidden upstream dependencies, overlapping TVL, liquidation impact and actual fallback use need additional evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_block_by_number` | Ethereum eth_getBlockByNumber | Ordered transaction hashes and block clock | block as a hex height, full_transactions=false | One canonical block |
| `ethereum.eth_call` | Ethereum eth_call | Read-only ABI return bytes | transaction with to and input, block as a hex height | A fixed contract read |

For directory overlap, intersect listed addresses at a single revision and leave all chain state unknown. Omit `result_id` and the first CLI file for that mode. For block verification save the header, then for each market read getSourceOfAsset(asset) with 92bf2be0 and getFallbackOracle() with 6210308c. Finally read latestRoundData() with feaf968c once per distinct direct feed in first appearance order. A zero backup means no configured address in this read. A zero primary or unverified adapter stops the calculation.

Use finalized heights. For every read set transaction.to to the specified contract and transaction.input to 0x, the eight selector digits and any argument left padded to 64 hex digits. Decode the single calls[0].return_data as the fixed sequence of 32-byte words. Confirm the documented deployment, contract version, units and effective dates before selecting the ABI. Reject upgrades, ambiguous identities and unsupported layouts.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Oracle state | blocks[].block.timestamp and calls[].return_data for roundId, answer, startedAt, updatedAt and answeredInRound | Seconds and feed identity at a common block |
| Derived | Staleness | Block timestamp minus updatedAt compared with heartbeat_seconds | Flag invalid rounds first and ages strictly above the stated threshold |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:protocol-dependency-review/scripts/analyze.py` | Find shared oracle dependencies in Ethereum market directories and check direct feed rounds at a pinned block. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run protocol-dependency-review analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Shared source | Which lending markets share the same oracle feed for this collateral? | Intersect exact configured feed addresses for the same asset | Count each market once without adding collateral values |
| Round validity | Which market needs review first if an oracle round misses its heartbeat? | Check positive signed answer, round order, update and heartbeat before using the feed | A configured backup does not establish successful failover |

## 4. Result Delivery

**Result.** Separate documented intersections from on-chain checks. List each verified feed, its markets, round, age, heartbeat and backup. Flag invalid and late rounds with the source used to validate the mapping.

**Rationale.** A configured backup does not establish successful failover. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

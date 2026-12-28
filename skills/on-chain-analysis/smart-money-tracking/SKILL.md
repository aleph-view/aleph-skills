---
name: smart-money-tracking
description: Track an explicitly selected watchlist wallet over a bounded interval.
  Rank token contracts by net reported USD value of observed swap legs and explain
  missing coverage.
metadata:
  id: skill:smart-money-tracking
  version: 0.5.0
  category: On-chain Analysis
---

# Smart Money Tracking

## 1. Definition

### Core Capability and Objective

Which token contracts did a watched public address accumulate or distribute by reported swap value during a stated interval?

### Applicability and Scope

Use a wallet selected before the inquiry. Selection is a monitoring choice. A label, one trade or a profitable period cannot establish skill. Compare reported swap legs only. Avoid inferring identity, current holdings or a completed investment.

### Research Subject

One supported EVM network, full transaction sender address and exact token contracts. An event key identifies one swap observation. Several events can share a transaction hash. Routed legs are not independent investment decisions.

### Input Parameters

Specify `eth`, `base`, `bsc` or `arbitrum`, one address and an explicit UTC interval in seconds with an inclusive start and exclusive end. The maximum span is 30 days. Request one page of up to 300 trades, excluding anomalies. Default to 100 rows.

### Capability Limits

The analysis covers one saved trade page. An initial cursor or a next cursor leaves the interval incomplete. A terminal page can start in the middle of a sequence. Never count an absence on a partial page as a zero. Exclude unverified senders and disclose omissions from delegated or routed execution. Transfers, costs, liabilities and profit require separate evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:wallets:trades` | Trades by Wallet Address | Token legs, reported USD value and sender | network, address, from, to, per_page | One indexed swap event |

Use `search_datasets` and `load_resource` with `data:onchain:wallets:trades`. Reuse a matching complete page. Otherwise check the price, page size and available Points before one `query_data` request with method `rest`, presentation `saved` and a fresh request UUID. Use UTC seconds for both bounds, omit token filters and leave anomalies disabled. Retain the request and use the same UUID for uncertain delivery.

Page through the saved document using `read_result`. Distinguish a display cursor from `result.context[0].next_cursor`, which identifies another upstream page. An explicit null upstream cursor closes that page sequence. Check the original request for any token or cursor restrictions. A further upstream page requires a separate authorized read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observation | resource_id, block_timestamp, tx_hash and tx_from_address | Event identity and sender |
| Native | Swap sides | from_token_address and to_token_address | Contracts sent and received |
| Native | Trade size | volume_in_usd | USD once per observed swap |
| Derived | Net purchase value | Sum received leg USD less sent leg USD for the same contract | USD by contract |
| Derived | Transaction count | Count distinct hashes among verified events | Transactions, separate from event count |

> **Note** Each priced swap contributes opposite values to its token legs. Never sum both sides to estimate gross turnover. An unpriced observation makes the affected net values unknown. Reject missing or repeated event identifiers and ambiguous pairs. Exclude rows with missing time, unverified senders or uncertain anomaly status and disclose counts.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:smart-money-tracking/scripts/track.py` | Verify the selected sender, interval and event identities, then aggregate signed USD values by contract. |

> **Note** Supply the saved `result_id` and script ID as `script_path` to `run_python`, with `presentation="saved"` and `args=["--address","<address>","--network","eth","--start","<seconds>","--end","<seconds>"]`. Replace each placeholder and use the matching network. Inspect `result.stdout`. Locally run `aleph skill run smart-money-tracking track.py <saved-file>` followed by the same arguments.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Rank positive legs | What was the address buying? | Order contracts with positive net USD, then compare opposing legs. | A positive amount indicates observed net buying by value. It does not establish the remaining balance. |
| Assess routing | Do repeated trades reflect separate transactions? | Compare event keys, transaction hashes and intermediate token legs. | Several swaps may form one route. Intermediate value can cancel. |
| Check coverage | Is an interval claim supportable? | Check the first-page request, upstream cursor, times, prices and sender exclusions. | Restrict the conclusion to the verified page whenever coverage is open. |

## 4. Result Delivery

**Result.** Lead with the exact network, address, UTC interval, positive contract ranking and signed USD amounts. State whether the evidence covers the whole interval.

**Rationale.** Include result and script IDs, contract addresses, sent and received amounts, event and transaction counts, excluded observations and pricing gaps. Preserve the distinction between swap value, cost basis and account profit.

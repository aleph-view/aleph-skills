---
name: portfolio-activity-analysis
description: Count observed wallet trades and issued-token transfers over a closed
  UTC interval. Match their transaction hashes, separate event counts from transaction
  counts and identify directional evidence gaps.
metadata:
  id: skill:portfolio-activity-analysis
  version: 1.2.1
  category: Wallet Analytics
---

# Portfolio Activity Analysis

## 1. Definition

### Core Capability and Objective

Which transaction hashes appear on both the wallet's trade and token transfer pages? How many individual events share those hashes?

### Applicability and Scope

Use one public EVM wallet and one network. A trade page alone supports an indexed event count. Add a transfer page for a comparison of observed transaction hashes or use that page alone for transfer directions. A counterparty, router or fee payer does not establish ownership.

### Research Subject

One indexed event per resource ID within each feed and one transaction per network and full hash. A transaction can contain multiple fills, multiple token transfers or both. Preserve the event types separately.

### Input Parameters

Set `--network ID`, `--member ADDRESS`, `--start SECONDS` and `--end SECONDS` using an inclusive UTC start and exclusive end. Use a closed interval of at most 30 days. Pass the same explicit boundaries to each query. For a pair, add `--add ID` with the other saved result.

### Capability Limits

The transfer feed covers issued tokens and omits native transfers. Hash overlap shows co-occurrence. A transfer missing from the trade page can be an unobserved trade leg, a fee, a self-transfer, a reward or a movement between accounts. It cannot establish a deposit, withdrawal, settlement or external cash flow. An indexed trade requires separate successful receipt and balance evidence before classifying a confirmed swap.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:wallets:trades` | Trades by Wallet Address | Indexed trades, sides, sender and hash | network, address, from, to, per_page | One indexed DEX event |
| `onchain:wallets:transfers` | Token Transfers by Wallet Address | Issued-token transfers with parties and direction | network, address, from, to, per_page | One indexed token movement |

Use `search_datasets` and `load_resource` with the `data:` prefix. Check access and cost before authorized `query_data` reads with method `rest` and presentation `saved`. Reuse a page with matching scope when possible. Keep the original request, token and direction filters, anomaly setting and any input cursor. Saved defaults can differ from the actual request. For general wallet coverage omit token and direction filters. The trade feed excludes flagged anomalies by default.

Read each complete saved page via `read_result`. A further upstream page requires its own query with the exact previous `context[].next_cursor` and otherwise unchanged parameters. Stop on stalled cursors. This script compares at most one page per feed per run. Do not add separate page counts together. A missing cursor field leaves page coverage unknown. A null next cursor alone does not establish that the read started on the first page.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Event identity | trades[] or transfers[] with resource_id, tx_hash and block_timestamp | Dated event in the selected interval |
| Derived | Distinct events | Unique resource IDs within a feed, requiring a full transaction hash | Event count, excluding missing identities and unresolved timestamps |
| Derived | Distinct transactions | Unique lowercase tx_hash within each feed | Hash count, preserving separate fills per hash |
| Derived | Matched hashes | Intersection and differences of the two hash sets | Transactions on both pages or on just one observed page |
| Derived | Transfer direction | Compare from_address and to_address with member and reported direction | Incoming, outgoing, self or unverified event counts |
| Native | Trade labels | kind, tx_from_address and is_anomalous | Reported sides with sender and anomaly checks |

> **Note** Preserve all source rows. Count exact duplicates once, reject conflicting records with a shared ID and report rows excluded by time or missing identity. A zero observed count cannot establish the absence of activity.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:portfolio-activity-analysis/scripts/settlements.py` | Match observed event pages and inspect transaction overlap, directions and coverage. |

> **Note** Use `run_python` with this `script_path`, the saved trade `result_id` and args `["--network","eth","--member","<wallet>","--start","<start>","--end","<end>","--add","<transfer_id>"]`. Locally run `aleph skill run portfolio-activity-analysis settlements.py results/<trade_id>.json` followed by those arguments. Replace placeholders with full IDs, address and Unix seconds. Save both documents in the same folder. Omit `--add` for a single page.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Trading frequency | How many transactions generated the observed fills? | Compare unique resource IDs with distinct hashes and reported trade sides | Routing and multiple executions may increase rows per hash. Review unmatched senders and anomalies. |
| Transfer matching | Which movements share trade hashes? | Compare the two hash sets for the same wallet, network, filters and UTC window | Even a shared hash cannot identify the economic role of each movement. |
| Coverage check | Are counts comparable? | Inspect pagination, date exclusions, missing IDs, duplicate rows and selected filters | An open cursor or different filters can explain unmatched hashes. Keep results page-specific. |

## 4. Result Delivery

**Result.** State the wallet, chain, window and page scope. Give event and transaction counts per feed, any shared hashes and observed directions. Separate unverified settlement and funding questions.

**Rationale.** Preserve result IDs, original requests, cursor states, deduplication rule, omitted rows and counterexamples. Describe which additional evidence would be needed to classify external principal.

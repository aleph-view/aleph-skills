---
name: whale-transfer-and-venue-flow-review
description: Classify large Ethereum token transfers across a fixed monitored address
  boundary, isolating internal activity and mint or burn events.
metadata:
  id: skill:whale-transfer-and-venue-flow-review
  version: 1.0.0
  category: Wallet Analytics
---

# Whale Transfer and Venue Flow Review

## 1. Definition

### Core Capability and Objective

Which large transfers crossed my monitored venue address boundary?

Classify large Ethereum token transfers across a fixed monitored address boundary, isolating internal activity and mint or burn events.

### Applicability and Scope

Use Bitquery EVM.Transfers on Ethereum within the four-day real-time coverage window. Did large external inflows exceed outflows after excluding internal transfers? A large internal transfer cannot establish inflow.

### Research Subject

One fungible token and a frozen public address list. Treat a supplied venue boundary as a scenario. Without independently dated evidence, leave all entity labels unknown.

### Input Parameters

Supply `--token ADDRESS --members ADDRESS,ADDRESS --minimum UNITS --start UTC --end UTC`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

The address list alone cannot identify a centralized exchange. Inbound transfers do not establish deposits or sales. Internal movements beyond the defined set, private address ownership and ultimate beneficiaries remain unknown.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `l4:bitquery.EVM.Transfers` | EVM.Transfers | Successful fungible token transfers | start, end, token, members | Indexed transfer |

Use lowercase token and member addresses in the given order. Request either endpoint in the set. Preserve full transfer indexes, sender and receiver. Count a repeated transaction hash and transfer index only for exactly two reverse movements between the same distinct endpoints with matching block, transaction position and time. Report reciprocal_index_pairs and do not infer an ordering inside those pairs. Reject other collisions. Choose the native token-unit minimum before examining the distribution.

Use `search_tables` and `load_resource` with `data:l4:bitquery.EVM.Transfers`. Use method `graphql` with the original query below and a separate variables object. Keep start and end as UTC strings for [start, end). Require the entire window within the four days preceding each capture. Match the count selection to the rows. A count of 100 or more requires a separately approved narrower query. A zero count describes only the returned sample.

```graphql
query Observations($start: DateTime!, $end: DateTime!, $token: String!, $members: [String!]!) {
  EVM(network: eth, dataset: realtime) {
    Transfers(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Transfer: {Success: true Currency: {SmartContract: {is: $token}}} any: [{Transfer: {Sender: {in: $members}}}, {Transfer: {Receiver: {in: $members}}}]} limit: {count: 100}) {
      Block { Time Number }
      TransactionStatus { Success }
      Transaction { Hash Index } Transfer { Index Sender Receiver Amount Success Currency { SmartContract Fungible } }
    }
    totals: Transfers(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Transfer: {Success: true Currency: {SmartContract: {is: $token}}} any: [{Transfer: {Sender: {in: $members}}}, {Transfer: {Receiver: {in: $members}}}]}) { count }
  }
}
```

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. GraphQL settles on actual usage. A row cap does not bound the bill.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | Transfer.Index, Sender, Receiver, Amount and Currency.SmartContract | One directed movement at a recorded transaction and transfer index |
| Derived | Boundary totals | Partition mint or burn, internal, below minimum, inbound and outbound in order | Token units with no double counting |
| Derived | Large net inflow | Qualifying external inbound minus qualifying external outbound | Token units for this boundary only |

> **Note** Unrecognized counterparties stay unclassified by entity. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:whale-transfer-and-venue-flow-review/scripts/analyze.py` | Classify large Ethereum token transfers across a fixed monitored address boundary, isolating internal activity and mint or burn events. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run whale-transfer-and-venue-flow-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Flow review | Which direction dominates? | Compare external movements at or above the threshold | A large internal transfer cannot establish inflow |
| Classification audit | How sensitive is the result to exclusions? | Show zero-address movements and small external amounts separately | Unrecognized counterparties stay unclassified by entity |

## 4. Result Delivery

**Result.** Report the address-set assumption, token, threshold, each bucket and net observed flow. Cite transfer keys without claiming venue attribution.

**Rationale.** Compare external movements at or above the threshold. Show zero-address movements and small external amounts separately. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

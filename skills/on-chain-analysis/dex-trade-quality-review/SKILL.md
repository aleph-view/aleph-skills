---
name: dex-trade-quality-review
description: Test DEX turnover sensitivity by netting target-token swap legs within
  Ethereum transactions and isolating offsetting activity.
metadata:
  id: skill:dex-trade-quality-review
  version: 1.0.0
  category: On-chain Analysis
---

# DEX Trade Quality Review

## 1. Definition

### Core Capability and Objective

How much pool turnover disappears when I net opposite fills in the same transaction?

Test DEX turnover sensitivity by netting target-token swap legs within Ethereum transactions and isolating offsetting activity.

### Applicability and Scope

Use Bitquery EVM.DEXTrades on Ethereum within the four-day real-time coverage window. How much turnover remains if opposite legs in each pool transaction cancel? Equal opposite trades in different transactions stay separate.

### Research Subject

One Ethereum pool identified by the log emitter, one ERC-20 target and one complete time slice. Require a conventional pool where the emitter identifies a single pair.

### Input Parameters

Supply `--pool ADDRESS --token ADDRESS --start UTC --end UTC`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

A route may legitimately reverse direction. Neither an offset nor transaction origin proves common ownership, intentional manipulation, wallet settlement or wash trading.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `l4:bitquery.EVM.DEXTrades` | EVM.DEXTrades | Pool swap legs inside transactions | start, end, pool | Indexed swap |

Set pool to the lowercase log emitter. Keep both sides, transaction hash, origin and trade index. Require a single target side in every row. A trade index can recur on separate logs of the same transaction. Accept at most two rows at one hash and index, only for reversed currency pairs with matching origin, block and time. Report reciprocal_index_pairs. Reject repeated directions, extra rows at the same key and multiple token pairs from a single emitter. Exclude shared emitter designs.

Use `search_tables` and `load_resource` with `data:l4:bitquery.EVM.DEXTrades`. Use method `graphql` with the original query below and a separate variables object. Keep start and end as UTC strings for [start, end). Require the entire window within the four days preceding each capture. Match the count selection to the rows. A count of 100 or more requires a separately approved narrower query. A zero count describes only the returned sample.

```graphql
query Observations($start: DateTime!, $end: DateTime!, $pool: String!) {
  EVM(network: eth, dataset: realtime) {
    DEXTrades(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Log: {SmartContract: {is: $pool}} Trade: {Success: true}} limit: {count: 100}) {
      Block { Time Number }
      TransactionStatus { Success }
      Transaction { Hash From } Log { SmartContract } Trade { Index Success Buy { Amount Currency { SmartContract } } Sell { Amount Currency { SmartContract } } }
    }
    totals: DEXTrades(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Log: {SmartContract: {is: $pool}} Trade: {Success: true}}) { count }
  }
}
```

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. GraphQL settles on actual usage. A row cap does not bound the bill.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | Trade.Index, Trade.Buy.Amount, Trade.Sell.Amount and Currency.SmartContract | Token units on the selected side |
| Derived | Gross and net | Sum absolute units, then sum absolute signed totals by transaction | Target units before and after within-transaction cancellation |
| Derived | Initiator breadth | Count distinct Transaction.From values in each equal time half, then exclude all offsetting transactions and count again | Addresses per half. Withhold growth if a raw half is empty. An origin can be a router |
| Derived | Sensitivity | 100 × (gross − net) / gross, plus volume retained after removing all offsetting transactions | Percent and target units. Undefined ratio at zero gross |

> **Note** This is a sensitivity bound, with no finding of wrongdoing. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:dex-trade-quality-review/scripts/analyze.py` | Test DEX turnover sensitivity by netting target-token swap legs within Ethereum transactions and isolating offsetting activity. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run dex-trade-quality-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Quality check | How large is the offset? | Net opposing target legs only within a transaction | Equal opposite trades in different transactions stay separate |
| Conservative screen | What if all mixed transactions were removed? | Recompute gross excluding any transaction with cancellation | This is a sensitivity bound, with no finding of wrongdoing |

## 4. Result Delivery

**Result.** Compare raw and screened initiator counts across the two halves. Give original, netted and conservatively screened volumes, flag counts, receipt row indexes and plausible routing explanations.

**Rationale.** Net opposing target legs only within a transaction. Recompute gross excluding any transaction with cancellation. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

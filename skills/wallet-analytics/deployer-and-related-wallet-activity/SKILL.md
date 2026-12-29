---
name: deployer-and-related-wallet-activity
description: Check whether a verified direct Ethereum contract creator sent tokens
  to another address in the selected window. Report only observed one-hop transfers.
metadata:
  id: skill:deployer-and-related-wallet-activity
  version: 1.0.0
  category: Wallet Analytics
---

# Deployer and Related Wallet Activity

## 1. Definition

### Core Capability and Objective

Did the deployer send any tokens out during the observed window?

Check whether a verified direct Ethereum contract creator sent tokens to another address in the selected window. Report only observed one-hop transfers.

### Applicability and Scope

Use Bitquery EVM.Transfers on Ethereum within the four-day real-time coverage window. If an outgoing transfer was observed, which address received it first? Stop on indirect creation or conflicting earlier transfers.

### Research Subject

One direct creation transaction and the resulting ERC-20 contract. Reject factory creation or failed receipts. Preserve actual observed recipients as addresses only.

### Input Parameters

Supply `--token ADDRESS --creation TX_HASH --start UTC --end UTC`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Funding, control, affiliation, vesting and beneficial ownership cannot be inferred from one transfer. A creation receipt alone does not verify fungibility. A mint to the creator is incoming. If there is no qualifying outflow, report only that none was observed in this window. Withhold recipient and allocation claims. A late start supports only the first observed transfer within the sample.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_get_transaction_receipt` | Ethereum eth_getTransactionReceipt | Contract creation outcome | transaction_hash | Creation transaction |
| `l4:bitquery.EVM.Transfers` | EVM.Transfers | Successful fungible token transfers | start, end, token, members | Indexed transfer |

Supply the Ethereum creation receipt first. Match contractAddress, status, null to and creation hash. Then use the exact lowercase token and only the confirmed creator from receipts[].receipt.from as the members array in the GraphQL read. Check block and transaction indexes against creation.

Use `search_tables` and `load_resource` with `data:l4:bitquery.EVM.Transfers`. Find the creation receipt via `search_datasets` and load it separately for method `rest`. Use method `graphql` with the original query below and a separate variables object. Keep start and end as UTC strings for [start, end). Require the entire window within the four days preceding each capture. Match the count selection to the rows. A count of 100 or more requires a separately approved narrower query. A zero count describes only the returned sample.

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
| Native | Observations | receipts[].receipt.contractAddress, from, transactionIndex and Transfer.Amount, Sender, Receiver, Index | Creator evidence and transfer legs |
| Derived | Distribution | Sum positive creator outflows by distinct nonzero external destination | Token units excluding self-transfers, burns and receipts |
| Derived | Concentration | 100 × largest recipient amount / included total | Percent, undefined without observed distribution |

> **Note** A recipient address can belong to a custodian, a liquidity pool or another wallet. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:deployer-and-related-wallet-activity/scripts/analyze.py` | Check whether a verified direct Ethereum contract creator sent tokens to another address in the selected window. Report only observed one-hop transfers. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run deployer-and-related-wallet-activity analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Origin review | Is this the direct creator? | Match deployment hash, block position and created contract | Stop on indirect creation or conflicting earlier transfers |
| Distribution review | Who received the most? | Order one-hop movements and compare first recipient to largest cumulative recipient | A recipient address can belong to a custodian, a liquidity pool or another wallet |

## 4. Result Delivery

**Result.** Report the verified creator, window and excluded movements. Only when an external outflow is observed, give the first recipient address, totals and concentration.

**Rationale.** Match deployment hash, block position and created contract. Order one-hop movements and compare first recipient to largest cumulative recipient. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

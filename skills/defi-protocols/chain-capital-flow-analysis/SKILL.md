---
name: chain-capital-flow-analysis
description: Measure changes in pre-minted stablecoin inventory held by verified bridge
  programs on Solana. Compare two slots, attribute the movement by deployment and
  separate stock changes from transfer claims.
metadata:
  id: skill:chain-capital-flow-analysis
  version: 1.1.0
  category: DeFi Protocols
---

# Chain Capital Flow Analysis

## 1. Definition

### Core Capability and Objective

Measure changes in the bridge's non-circulating pre-mint inventory. Reconcile the same mint and custody authorities at two finalized Solana slots and identify the deployments responsible for the change.

### Applicability and Scope

Did the observed inventory rise or fall? Which deployment changed? Use for Solana CCTP deployments that document the custody and token minter seeds below. A different custody design requires different verification.

### Research Subject

One issuer-confirmed mint and one or more distinct official mainnet deployments. Confirm the protocol version, program, custody role and authority against the issuer's Solana program reference and public initialization code. Never infer custody from holder rank, address resemblance or an arbitrary account label.

### Input Parameters

Obtain the mint, decimal precision, ordered slots, evidence cutoff and requested deployments. Use the requested slots. Confirm the slot mapping separately for a calendar question. Select a consistent page depth, starting with 100 accounts unless specified. Check whether the intended custody accounts occur in both pages.

### Capability Limits

The issuer excludes this pre-mint inventory from circulating supply. A custody balance is a stock. Inventory can change through releases, replenishment, administrative actions or unrelated deposits. An unchanged balance can conceal offsetting events. These snapshots cannot establish settled transfers, bridge direction, net external flows or total chain supply. A slot difference alone gives no exact elapsed time.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `solana.get_token_holders_at_slot` | Solana getTokenHoldersAtSlot | Token accounts and authorities for a single mint at a specified slot | mint, slot, limit, sort_by | One ranked account per row plus snapshot metadata |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse matching saved receipts. Check permission and price before each new `query_data` REST read. Request the same mint at each slot with `balance_desc`, matching limits, separate request IDs and saved presentation. Inspect complete receipts using `read_result`. Stop if denied, cost is unknown or a required account is absent. A larger page can cost another read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observation key | snapshot.token_address, slot and sort_by | Exact mint and slot |
| Native | Custody identity | holders.token_account and owner_address | Match both program-derived accounts |
| Native | Amount | balance_raw and balance_tokens | Integer units and decimal token amount |
| Derived | Inventory change | Closing raw amount minus opening raw amount, divided by ten to the mint decimals | Native token units |
| Derived | Relative change | Change divided by positive opening inventory, multiplied by 100 | Percent. Leave undefined for zero opening stock |
| Derived | Combined movement | Sum changes across distinct verified custody accounts | Native units of one mint |

> **Note** Verify each public program ID using the current mainnet registry. Use a trusted Solana SDK locally to obtain canonical program-derived addresses and bumps. For example, with Python `solders`, call `Pubkey.find_program_address([b"custody", bytes(mint)], program)` and `Pubkey.find_program_address([b"token_minter"], program)` with mint and program parsed as Pubkey objects. The first result identifies the token account. The second identifies its authority. Match both at both slots. The calculation script rechecks the supplied bumps and derived address bytes. It cannot certify program legitimacy or choose canonical bumps independently.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:chain-capital-flow-analysis/scripts/analyze.py` | Check the declared custody and authority derivations, validate balances and compare observed inventories. |

> **Note** Use `run_python` with the script ID as script_path and the opening receipt ID as result_id. Pass string arguments `--add CLOSING_ID --mint MINT --decimals PRECISION --opening-slot FIRST --closing-slot LAST --as-of ISO_TIMESTAMP`. Repeat `--deployment LABEL PROGRAM CUSTODY_BUMP AUTHORITY_BUMP` for each verified deployment. Use a short version label and a timezone-aware cutoff. For CLI execution put the opening receipt path first and save both receipts as their IDs with a JSON extension in the same directory. Parse stdout as JSON and check exit status. Indexes are zero-based.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Inventory comparison | Has the balance moved? | Match account and authority at each slot and check the decimal scale against raw units | A missing row leaves the comparison unresolved |
| Deployment attribution | Which stock changed? | Compare individual deltas and reconcile their sum to the combined change | Distinct deployments may offset each other |
| Interpretation check | Does the change prove a transfer? | Require separate event-level evidence of releases, replenishments and message settlement | Without verified events, report only inventory |

## 4. Result Delivery

**Result.** Report the mint, slot pair, opening and closing non-circulating inventories and changes for each deployment and the combined set. State whether missing evidence limits the answer.

**Rationale.** Cite both saved receipts, retrieval times, source row indexes, official registry and custody definitions. Explain how the SDK verification and integer reconciliation were performed. Omit unrelated holders and distinguish local balance changes from broader flow claims.

---
name: wallet-approval-exposure
description: Measure current ERC-20 exposure for one known owner, token and spender
  at a single Ethereum block.
metadata:
  id: skill:wallet-approval-exposure
  version: 1.0.0
  category: On-chain Analysis
---

# Wallet Approval Exposure

## 1. Definition

### Core Capability and Objective

How much of my current balance is exposed to this spender allowance?

Measure current ERC-20 exposure for one known owner, token and spender at a single Ethereum block.

### Applicability and Scope

What amount remains exposed after an allowance is reset to zero? A very large allowance remains balance-limited.

### Research Subject

A standard ERC-20 token and a known spender. Confirm the owner, full addresses, decimal scale and a finalized block number. Never obtain private keys or signatures.

### Input Parameters

Supply `--owner ADDRESS --token ADDRESS --spender ADDRESS --block HEIGHT --decimals N`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

This bounds one standard allowance. At a zero balance, report zero exposed units and an undefined percentage. It excludes NFT operators, delegated permit systems, transfer restrictions and token-specific logic. Never combine spenders against the same balance or infer an actual loss.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_call` | Ethereum eth_call | Read-only ABI return word | transaction.to, transaction.input, block | One contract state read |

Check that the public MCP returns the registered read-only call contract and an allowed price. Request two state reads for the same token and explicit hex block. Supply balanceOf first, then allowance. Set transaction.to to the token and transaction.input to 0x70a08231 followed by the left-padded owner word, then 0xdd62ed3e followed by padded owner and spender words for the second read. Use no additional call fields.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | calls[].return_data and params.transaction.input | Two exact 32-byte unsigned words and their read selectors |
| Derived | Exposed amount | Minimum of raw balance and allowance divided by 10 to the verified decimals | Token units |
| Derived | Coverage | 100 × exposed raw amount / raw balance | Percent, undefined for a zero balance |

> **Note** A historical event alone cannot establish a live allowance. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:wallet-approval-exposure/scripts/analyze.py` | Measure current ERC-20 exposure for one known owner, token and spender at a single Ethereum block. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run wallet-approval-exposure analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Exposure | How much of this balance is covered? | Match both call inputs, contract and height | A very large allowance remains balance-limited |
| Revocation check | Does an old approval still matter? | Inspect the current allowance including an explicit zero | A historical event alone cannot establish a live allowance |

## 4. Result Delivery

**Result.** Give the block, owner, spender, balance, allowance and exposed units. Explain zero and maximum-word cases without suggesting a transaction.

**Rationale.** Match both call inputs, contract and height. Inspect the current allowance including an explicit zero. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

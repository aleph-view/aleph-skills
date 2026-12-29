---
name: wallet-trading-style-and-drift
description: Compare gross swap size and pool concentration for one Ethereum sender
  across two closed windows.
metadata:
  id: skill:wallet-trading-style-and-drift
  version: 1.0.0
  category: Wallet Analytics
---

# Wallet Trading Style and Drift

## 1. Definition

### Core Capability and Objective

Did median transaction size or pool concentration change for this wallet?

Compare gross swap size and pool concentration for one Ethereum sender across two closed windows.

### Applicability and Scope

Does the apparent shift remain after removing each period’s largest transaction? A routed transaction can create several pool legs.

### Research Subject

Two contiguous non-overlapping windows for the same Ethereum transaction initiator. Include all tokens in the selected non-anomalous feed.

### Input Parameters

Supply `--owner ADDRESS --start UNIX_SECONDS --seconds N`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Gross routed legs can overstate capital committed. The sender may route transactions for others. These windows describe gross swaps only. They cannot establish a persistent strategy, wallet PnL, skill or intent.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:wallets:trades` | Trades by Wallet Address | Wallet swap rows and cursor | network=eth, address, from, to, per_page | Individual observed swap |

Prefer an initiator with dated swap evidence in both periods. Check that an address is the transaction sender. A router, counterparty or token contract can yield two empty windows. State any selection bias.

Query from and to in Unix seconds for each window, earlier first. Set include_anomalous=false and request a page large enough to finish each window, at most 300 rows and 30 days. Require an empty next_cursor. Reconcile tx_from_address and count distinct swaps by resource_id. Retain pool_address in full. For uniswap-v4-ethereum require a 32-byte pool ID. For ekubo-v3-ethereum retain the 20-byte manager, hyphen and 32-byte key together. Other supported pools use a 20-byte address. Reject unrecognized formats.

If either closed window is empty, report no_comparable_swaps and withhold the comparison. An empty page does not prove inactivity beyond the requested coverage. Use observed trades only. The scheduled 4 January 2027 switch to Running Weighted Average Cost (RWAC) on Ethereum can shift wallet PnL values without changing field names. Never translate that difference into trading returns.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | trades[].tx_hash, resource_id, pool_address, block_timestamp, volume_in_usd | USD per recorded swap |
| Derived | Transaction size | Median of transaction-level sums of gross swap USD | USD per transaction |
| Derived | Pool HHI | Sum of squared pool shares of gross swap USD | Fraction from 0 to 1. Higher means more concentration |

> **Note** Avoid a strong conclusion when the change disappears. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:wallet-trading-style-and-drift/scripts/analyze.py` | Compare gross swap size and pool concentration for one Ethereum sender across two closed windows. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run wallet-trading-style-and-drift analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Behavior shift | Did typical size or concentration move? | Report the change in median size and HHI | A routed transaction can create several pool legs |
| Outlier check | Does one transaction drive the change? | Remove all legs of the largest transaction in each period, breaking ties by smallest hash | Avoid a strong conclusion when the change disappears |

## 4. Result Delivery

**Result.** Give both distributions, transaction counts, changes before and after exclusion and excluded hashes. Leave empty denominators undefined.

**Rationale.** Report the change in median size and HHI. Remove all legs of the largest transaction in each period, breaking ties by smallest hash. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

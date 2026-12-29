---
name: peer-valuation-and-dilution-comparison
description: Identify strict valuation rank reversals across a peer set and quantify
  each fully diluted premium.
metadata:
  id: skill:peer-valuation-and-dilution-comparison
  version: 1.0.0
  category: Market Analysis
---

# Peer Valuation and Dilution Comparison

## 1. Definition

### Core Capability and Objective

Which peers switch ranks when I compare circulating and fully diluted valuations?

Identify strict valuation rank reversals across a peer set and quantify each fully diluted premium.

### Applicability and Scope

Which coins jump ahead of another peer on a fully diluted basis? A tie cannot establish a reversal.

### Research Subject

One frozen group of comparable listed IDs at a common USD snapshot. Explain the economic reason for grouping the projects before looking at ranks.

### Input Parameters

Supply `--ids ID,ID [--max-age 600]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Fully diluted valuation depends on supply conventions. This screen cannot establish future issuance, unlock dates, fundamental value or investment quality.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Market capitalization, turnover and diluted values | vs_currency=usd, ids, page=1, per_page | Listed coin at last_updated |

Request the exact ordered list on a single USD page with enough rows. Check each source update against capture time using the selected age allowance in seconds. Compare complete positive pairs only. Use at least two pairs.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | coins[].market_cap, fully_diluted_valuation, last_updated | Circulating and diluted USD valuations |
| Derived | Rank | 1 + count of strictly larger peer values for that measure | Descending competition rank with ties |
| Derived | Premium | 100 × (diluted value − circulating value) / circulating value | Percent within a coin |

> **Note** An absent FDV can otherwise move another coin’s rank. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:peer-valuation-and-dilution-comparison/scripts/analyze.py` | Identify strict valuation rank reversals across a peer set and quantify each fully diluted premium. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run peer-valuation-and-dilution-comparison analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Rank reversal | Which peer overtook another? | Require strictly lower float value and strictly higher diluted value | A tie cannot establish a reversal |
| Coverage | Why did the rank change? | Use identical paired names in both sorts and show unranked IDs | An absent FDV can otherwise move another coin’s rank |

## 4. Result Delivery

**Result.** Show both values and ranks per coin, the overtaken IDs, premium, paired count and exclusions. Verify supply conventions before interpreting an outlier.

**Rationale.** Require strictly lower float value and strictly higher diluted value. Use identical paired names in both sorts and show unranked IDs. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

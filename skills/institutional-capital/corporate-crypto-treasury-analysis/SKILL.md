---
name: corporate-crypto-treasury-analysis
description: Compare consecutive reported crypto treasury balances for one public
  company and reconcile the change in units with the reported treasury transaction.
metadata:
  id: skill:corporate-crypto-treasury-analysis
  version: 1.0.1
  category: Institutional Capital
---

# Corporate Crypto Treasury Analysis

## 1. Definition

### Core Capability and Objective

How much did one company's reported bitcoin balance change between the latest two treasury records? Check whether the reported net transaction explains the difference in units.

### Applicability and Scope

Use for reported corporate crypto balances and transactions tied to a single asset. Check source document links and the issuer's ownership scope. Keep custodial assets, ETF holdings and government reserves separate.

### Research Subject

One verified corporate entity ID, one coin ID and two consecutive transaction observations. Preserve source URLs and distinguish transaction dates, reporting periods, filing acceptance times and retrieval time.

### Input Parameters

Resolve the company and asset first. For Strategy and bitcoin use `strategy` and `bitcoin`. Default to the latest pair on a ten-row page ordered by descending transaction date. For additional comparisons choose the number of adjacent pairs from that page. Report the observed and requested counts separately if the page is too short.

### Capability Limits

An event date cannot establish what was public at a historical cutoff. A linked transaction page alone does not establish a filing date, accounting basis, quarter-end balance, audited fair value or amendment history. For a filing-specific comparison inspect primary disclosures with matching ownership and measurement scope. Leave the filing conclusion open if they are unavailable.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.public_treasury.transactions` | Crypto Treasury Transaction History by Entity ID | Dated reported holdings, changes, transaction values and source links | entity_id, coin_ids, page, per_page, order | One reported event per entity and coin |

Use `search_datasets` and `load_resource(id="data:market.public_treasury.transactions")`. Reuse a compatible saved document. Check access and price before a new `query_data` REST call with `dataset_id="data:market.public_treasury.transactions"`, `params={"entity_id":"strategy","coin_ids":"bitcoin","page":1,"per_page":10,"order":"date_desc"}`, a new request UUID and `presentation="saved"`. Replace the example IDs with the verified company and coin. Stop at denied access or unknown cost.

Read all `result.transactions` via `read_result` cursors. Verify the original request, coin identity, date order, event type and links. Each upstream page requires a separate authorized read. A full first page leaves older history open. A time gap between transactions does not establish an absence of intervening disclosures. Do not skip an inconvenient record or merge unrelated events on the same date.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Event and evidence | date, type, source_url | Unix time in seconds or milliseconds normalized to UTC, event label and document reference. |
| Native | Balance and reported change | holding_balance, holding_net_change | Coin units after the event and reported signed change. |
| Derived | Balance change | Later balance minus earlier balance | Coin units. Divide by the positive opening balance and multiply by 100 for percent. |
| Derived | Residual | Balance change minus later reported change | Coin units. Zero shows arithmetic agreement for this pair. |
| Native | Transaction value | transaction_value_usd | USD for the event. Keep separate from the fair value of the entire balance. |

> **Note** Remove identical repeated records. Reject ambiguous ordering, future times and missing endpoints. If the net change is absent, the balance comparison may remain valid while the residual stays unknown. Require distinct source links for a comparison between linked disclosures.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:corporate-crypto-treasury-analysis/scripts/analyze.py` | Verify scope and chronology, compare adjacent holdings and reconcile the later reported net change. |

> **Note** Call `run_python` with this `script_path`, the saved `result_id`, `args=["--entity","strategy","--coin","bitcoin"]` and `presentation="saved"`. Add `--pairs N` for more adjacent comparisons. Read `result.stdout` as JSON. For a local replay run `python3 scripts/analyze.py RESULT_ID.json --entity strategy --coin bitcoin` with the original result ID as the file stem. Exit 2 indicates insufficient evidence.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Holdings comparison | Did the reported treasury grow? | Compare adjacent balances in coin units and give the actual event dates. | A change in reported units cannot by itself identify a purchase, sale or internal transfer. |
| Transaction reconciliation | Does the reported transaction explain the change? | Compare the delta with the signed holding change and inspect the linked sources for scope changes. | A nonzero residual may reflect missing or revised events, precision or different perimeters. Agreement cannot establish filing completeness. |

## 4. Result Delivery

**Result.** State the company, asset, event dates, both balances, change in units and percent, and reconciliation residual. Distinguish a single observation from a comparison and an empty page from a failed read.

**Rationale.** Give original event types, row positions, document links, receipt and calculation IDs, retrieval time, coverage and unresolved scope. State which documents were actually reviewed. Preserve the latest valid baseline if a repeat read fails.

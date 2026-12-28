---
name: onchain-perpetual-market-discovery
description: Rank Hyperliquid perpetual contracts by reported USD open interest and
  rolling volume, then identify overlap and negative funding indicators among the
  leaders.
metadata:
  id: skill:onchain-perpetual-market-discovery
  version: 1.0.0
  category: Market Analysis
---

# Onchain Perpetual Market Discovery

## 1. Definition

### Core Capability and Objective

Identify which Hyperliquid perpetuals lead by open interest (OI), which lead by rolling turnover and which appear on both lists. Flag negative funding indicators among the largest OI contracts.

### Applicability and Scope

Which of the ten largest recently traded perpetuals on this exchange show negative funding? Which contracts concentrate both outstanding positions and recent activity? Compare a single returned cross-section.

### Research Subject

One exchange ID, exact perpetual symbol and reported underlying identifier where available. Keep the full native symbol and quote, including any builder prefix. Exclude dated, expired and unverified symbols. Keep the reported target asset separate from the symbol suffix.

### Input Parameters

Use the unexpired Hyperliquid ticker response. Default to the top three per measure and trades in the hour before receipt. Override the list size or trade age with a positive integer. For the native universe omit builder-prefixed contracts by default. For an exchange-wide question use `--include-builders` to include all returned perpetuals, then compare with the native list. Report the actual scope.

### Capability Limits

Last trade time is a recency check. It cannot date the OI or the funding indicator. Exchange coverage may be incomplete. This screen cannot measure changes in native positions, settled funding or persistence across rolling windows.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.exchange_details` | Derivatives Exchange Data by ID | Exchange identity and perpetual tickers with USD OI, converted turnover, last trade and funding indicator | id, include_tickers | One exchange snapshot and one row per returned ticker |

Use `search_datasets` and `load_resource(id="data:market.derivatives.exchange_details")`. Reuse a matching saved document. After checking price and access, use one `query_data` REST request with `dataset_id="data:market.derivatives.exchange_details"`, `params={"id":"hyperliquid","include_tickers":"unexpired"}`, a fresh request UUID and `presentation="saved"`. Stop on denial or unknown cost. Read the complete `result.exchanges` and `result.tickers` via `read_result` cursors. Confirm the original request, exchange name and number of returned perpetuals. Compare the returned count with `number_of_perpetual_pairs`. A gap leaves the venue-wide ranking unverified.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Eligibility | symbol, contract_type, expired_at, last_traded | Unique perpetual and Unix trade time within the trade-age limit. |
| Native | Exposure and activity | open_interest_usd, converted_volume.usd | USD outstanding and rolling 24-hour volume. Use each valid population separately. |
| Derived | Rank and concentration | Descending value, then ascending symbol. Share = 100 × value / sum of eligible values for that measure | Rank and percent. A zero denominator leaves the share unknown. |
| Derived | Funding exception | funding_rate below zero among the OI leaders | Count and list. Preserve zero and missing indicators separately. |

> **Note** Rank reported USD OI directly. Multiplying it by the mark would count price twice. Read numeric strings in `converted_volume.usd` as decimals. Leave missing converted amounts unknown. Never substitute raw base volume.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:onchain-perpetual-market-discovery/scripts/review.py` | Return both leader lists, denominators, overlap, funding exceptions and exclusions. |

> **Note** Call `run_python` with this `script_path`, the saved exchange `result_id`, `args=["--top","10"]` and `presentation="saved"`. Add `--include-builders` for an exchange-wide sample. Use `--age-s N` to change trade age. Read `result.stdout` as JSON. For a local replay run `python3 scripts/review.py RESULT_ID.json --top 10 --include-builders` using the actual saved ID as the file stem.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Joint concentration | Where do recent activity and outstanding exposure coincide? | Intersect the two top sets on positive values and show each share and denominator. | Large turnover can coexist with small outstanding positions. Missing volume can mask overlap. |
| Funding exceptions | Which OI leaders have negative indicators? | Rank by OI before filtering by sign. Report unavailable rates and cutoff ties. | An indicator describes this retrieval. Compare native and builder-inclusive results before generalizing. It cannot establish a settlement schedule or a payment. |

## 4. Result Delivery

**Result.** State the venue, receipt time, trade-age limit and returned sample. Give the requested ranks, USD amounts, shares, overlap and negative funding indicators. Distinguish no negatives from unknown signs or a failed read.

**Rationale.** Preserve evidence and calculation IDs, reported perpetual count, source rows, trade times, missing measures and excluded contracts. Keep any difference between listed and returned counts visible. On a repeat compare only matching selections and retain the last valid baseline on failure.

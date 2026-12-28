---
name: market-breadth-and-rotation
description: Measure crypto market breadth, token rankings, altcoin rotation, the
  share of peers that outperform Bitcoin, and leadership changes across market cap
  ranks.
metadata:
  id: skill:market-breadth-and-rotation
  version: 2.1.2
  category: Market Analysis
---

# Market Breadth and Rotation

## 1. Definition

### Core Capability and Objective

Test whether gains extend beyond the largest assets and whether leadership is changing. Separate the effects of weighting, benchmark choice and membership changes.

### Applicability and Scope

Use for “Are most of the top 100 up?” or “Are smaller assets catching up with BTC?” Use Market Sector Discovery for sector selection and the existing asset specialists for individual names.

### Research Subject

Consecutive global USD market cap ranking pages from rank one, collected over a short interval per board. Identify members by coin ID and preserve the published rank.

### Input Parameters

Default to `--top 100`, `--period 24h` and `--max-age-min 60`. Choose at least two ranks and a return horizon of 1h, 24h, 7d, 14d, 30d, 200d or 1y. Use a positive freshness limit. Set `--max-skew-min` for page collection tolerance (default 10 minutes). Repeat `--exclude ID` for verified exclusions and `--previous ID` for pages of an earlier complete board in order.

### Capability Limits

Current constituents create survivorship bias. End weights are descriptive. A peer group can contain stablecoins and duplicate exposures. Identify and document exclusions before making a claim about altcoins. Rank changes alone cannot measure capital transfers.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | result.coins with ranks, cap, returns and updates | Global USD ranking with the selected return horizon | One coin ID per board |

Retrieve consecutive pages in descending capitalization order with identical scope until the requested ranks are covered. Keep missing ranks visible. For migration reuse a genuinely earlier saved board with the same inclusion convention. A trailing return on the current board cannot recover former constituents.

Find the required datasets with `search_datasets` and inspect their `data:` contracts with `load_resource`. Reuse saved results with matching scope and cutoff. For authorized reads only, use `query_data` with REST and saved presentation. Inspect complete documents with `read_result` when previews omit rows. Identify unavailable sources and separate test data from observations.

Some v1.0.0 receipts include `ids=bitcoin`, `names=Bitcoin` and `symbols=btc` even for an unfiltered request. Check each original request before using `--verified-global`. Use this option only if all requests omitted coin and category filters and the returned USD board has consecutive ranks starting with Bitcoin at one through at least the requested size. Preserve the receipt unchanged and disclose any `saved_filter_defaults` or `previous_saved_filter_defaults` in the report. If the original request is unavailable, the board is incomplete or different filters appear, leave global breadth unresolved.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Ranking and age | id, market_cap_rank, market_cap, last_updated | Published rank, USD and source time |
| Derived | Participation | 100 × count(r > 0) / count(valid r) | Percent advancing, with flat and negative counts |
| Derived | Missing-data bounds | 100 × advances / target count through 100 × (advances + unknowns) / target count | Range after named exclusions, including missing ranks |
| Derived | Weighting gap | sum(market_cap × r) / sum(market_cap) − mean(r) for the same positive-cap rows | Percentage points separating large and equal weights |
| Derived | BTC outperformance | 100 × count(peer r > bitcoin r) / comparable non-BTC peers | Percent strictly beating BTC, ties do not win |
| Derived | Migration | Earlier market_cap_rank − current market_cap_rank and change in advancing share within initial bands | Places gained and percentage points among matched members |

> **Note** Use price_change_percentage_{period}_in_currency for r, with price_change_percentage_24h as a 24h fallback only. Omit returns older than the age limit or dated after collection. Use excluded_quotes to distinguish stale prices from dates after the relevant page retrieval. Keep ranks without a source timestamp in the denominator for bounds, exclude their returns and caps from dated comparisons, and list them as unverified. Named exclusions retain their original ranks. The top-ten cap share describes the unfiltered board only when complete.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:market-breadth-and-rotation/scripts/analyze.py` | Return ranked IDs, coverage, breadth bounds, equal and cap-weight comparisons, BTC-relative strength and optional matched cohorts. |

> **Note** Pass this ID as `script_path` to `run_python` with the primary saved `result_id`. Supply analysis options in `args`, repeating `--add ID` for each additional current receipt. Preserve the evidence IDs for replay.

## 3. Analysis Methods

Choose the comparisons that resolve the question. Use the same horizon and inclusion rules for both sides of each comparison.

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Majority test | Is the rally broad? | Check the advance range against 50%, then show median return and counts | If the range crosses 50%, report the observed fraction and leave the majority unresolved. A narrow majority near zero may be economically small. |
| Leadership by size | Are a few leaders carrying returns? | Compare the paired weighting gap and advancing fractions at ranks 1–10, 11–50, 51–100, 101–250 and beyond | A positive gap with weak lower bands supports concentrated gains. Check the matched sample before attributing the gap to size. |
| Relative leadership | Are altcoins outperforming? | Compare peer win rate and ETH minus BTC in percentage points with outright advances | Beating a falling BTC can still mean losses. Without a valid BTC return withhold the comparison. |
| Rotation over time | Is leadership spreading or did the membership change? | Separate entries and exits from matched returns grouped by original rank, skipping repeated quotes | A stronger current band with flat initial-cohort breadth can reflect re-ranking. Check potential_overlap. A change in rolling returns cannot isolate gains since the earlier snapshot. |

## 4. Result Delivery

**Result.** Give the requested ranked sample or a participation verdict with horizon, valid count, exclusions and uncertainty bounds. Label unfiltered non-BTC results as peer comparisons.

**Rationale.** Show the decisive comparison, its denominator and quotation times. For a shift, give both board dates, matched counts and changes in membership. Avoid inferring rotation from a single snapshot.

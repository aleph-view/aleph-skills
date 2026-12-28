---
name: cross-venue-funding-comparison
description: Compare the signs of reported perpetual funding indicators at two exchanges
  for the same asset. Check whether either sign reversed between two comparable snapshots.
metadata:
  id: skill:cross-venue-funding-comparison
  version: 1.1.0
  category: Market Analysis
---

# Cross-Venue Funding Comparison

## 1. Definition

### Core Capability and Objective

Do two perpetual contracts show the same funding direction on a recent ticker page? Did either indicator reverse between two observations? Keep the original values and distinguish a reversal from a move to or from zero.

### Applicability and Scope

Use one saved page for a direction check and two for a change over time. Both contracts must appear on each selected page. A favorable-looking difference can arise from different venue schedules or observation times.

### Research Subject

One coin ID and base index, two distinct exchange IDs and the exact perpetual symbol on each venue. Verify the intended contracts, underlying, quote assets, expiry status and sign conventions. Preserve exchange-specific prefixes and suffixes. Do not substitute another listing of the same coin.

### Input Parameters

Specify the exchange and symbol pairs, UTC evidence cutoff, maximum age of each last trade at receipt time and maximum difference between the two trade times in seconds. Set the limits before inspection using the user's freshness requirement or a documented monitoring rule. Clarify ambiguous contracts or timing limits that would change the result.

### Capability Limits

An exchange ticker reports an indicator with unspecified funding scale and period. Only its numeric sign is compared. A last trade does not timestamp the funding calculation. Leave settled rates, comparable rate differences, accrued payments and personal costs unknown. If the question requires settled funding, state that actual settlement histories and aligned intervals are required.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.tickers` | Derivatives Tickers List | Find two contracts for the same coin and inspect funding indicators and trade clocks | coin_ids, contract_type, page, per_page, order | One exchange and ticker on a page |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse a matching saved receipt first. Check access and cost before a new `query_data` REST read. Use a fresh request UUID and saved presentation. For a first check request one coin ID, `contract_type` set to `perpetual`, page 1, 100 rows and `open_interest_desc` order. Follow `read_result` cursors to recover the saved document. A local cursor cannot recover omitted exchange rows. Stop at denied access or unknown cost.

Inspect the original request and the returned rows. Saved parameters can include unused example filters. Require the same actual selection, page and order on a prior receipt. A full page can omit relevant contracts. Report a missing or duplicated key as insufficient evidence. Do not substitute a nearby row.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Contract key | tickers.exchange_id, symbol, coin_id, index_id, contract_type, expired_at | Match both unexpired perpetuals and reject conflicting reference assets |
| Native | Funding indicator | tickers.funding_rate | Source units. Positive, negative and zero are distinct |
| Derived | Trade age | saved_at minus last_traded_at | Seconds for each ticker in its own receipt. Reject negative or excessive age |
| Derived | Trade skew | Absolute difference between the two last_traded_at values | Seconds. Reject a difference above the selected limit |
| Derived | Sign agreement | Compare both signs on one page | Two zeros agree. A single zero differs from either signed value |
| Derived | Sign change and reversal | Compare each contract with its prior sign | A positive to negative or negative to positive move is a reversal. A move involving zero can change the sign category without reversing direction |

> **Note** Require increasing receipt and trade times for a change comparison. A missing observation is unknown. Keep trade ages distinct from the elapsed time between receipts.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:cross-venue-funding-comparison/scripts/review.py` | Match the two contracts, check trade clocks and compare funding indicators and reversals. |

> **Note** Use `run_python` with this script path, the later saved page as `result_id` and saved presentation. Supply `--coin COIN_ID --base INDEX_ID --venues A B --symbols SYMBOL_A SYMBOL_B --as-of UTC_TIMESTAMP --max-age SECONDS --max-skew SECONDS`. For a prior observation add `--previous RESULT_ID`. Use individual string arguments and a zoned ISO timestamp. Read JSON from `result.stdout`. With the CLI, keep both original receipt filenames in one directory and pass the later document first.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Compare directions | Are the two reported signs alike? | Check age and skew, then compare the two indicators on the same returned page | Sign disagreement can reflect different funding periods. Withhold any estimate of the economic spread |
| Check reversals | Did either contract switch direction? | Match the same exchange and symbol at both times. Compare the earlier and later signs separately for each contract | Both contracts can reverse while still disagreeing. Two observations cannot locate the turning time or show persistence |
| Test timing sensitivity | Does the observation satisfy a stricter freshness rule? | Repeat the check using the user's tighter age or skew bound on the same receipts | A newly excluded row makes the stricter comparison inconclusive. Do not widen a failed bound silently |

## 4. Result Delivery

**Result.** Report whether the two signs agree at each observation and which contracts reversed. Show both exchange and symbol pairs, source values, timestamps, elapsed time, trade ages and skew. Identify any failed filter. State explicitly that the result covers reported indicators.

**Rationale.** Cite receipt IDs, original selectors, row indexes, UTC cutoff, comparison limits and excluded observations. Explain any incomplete coverage or timing mismatch. For repeated reviews preserve the previous valid baseline after a failed or incompatible observation.

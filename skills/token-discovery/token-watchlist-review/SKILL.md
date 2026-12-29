---
name: token-watchlist-review
description: Track a frozen watchlist through changes in market cap and rolling volume.
  Retain all original IDs, including missing names.
metadata:
  id: skill:token-watchlist-review
  version: 1.0.0
  category: Token Discovery
---

# Token Watchlist Review

## 1. Definition

### Core Capability and Objective

Which coins on my watchlist still pass the original volume and market cap rules?

Track a frozen watchlist through changes in market cap and rolling volume. Retain all original IDs, including missing names.

### Applicability and Scope

Which coins still qualify, and which fell below only one threshold? A rising price alone cannot rescue falling volume.

### Research Subject

Two ordered USD snapshots for one fixed list of market coin IDs and two original minimums. Match by ID even if row order changes.

### Input Parameters

Supply `--ids ID,ID --min-cap USD --min-volume USD [--max-age 600]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

A missing, stale or unrevised mark stays unknown. Exit means removal from the screen. It gives no trading instruction.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Market capitalization, turnover and diluted values | vs_currency=usd, ids, page=1, per_page | Listed coin at last_updated |

Request page one for these exact IDs in order, with per_page large enough for all. Save the first list while all members qualify and use the same identifiers on the review date. Supply the baseline first. The time allowance in seconds covers feed lag at each capture. Confirm name changes or migrations separately.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | coins[].id, market_cap, total_volume, last_updated | USD market value and rolling 24-hour USD turnover |
| Derived | Failures | Count values strictly below the two inclusive floors | Zero retains, one needs review, two exit |
| Derived | Coverage | Known decisions divided by the original list size | Missing names remain in the denominator |

> **Note** Recheck identity before assigning a status to a successor. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:token-watchlist-review/scripts/analyze.py` | Track a frozen watchlist through changes in market cap and rolling volume. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run token-watchlist-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Rule review | Which names still qualify? | Check both measures against the original rule on both dates | A rising price alone cannot rescue falling volume |
| Evidence audit | Did a name disappear? | Compare IDs, timestamps and the two row indexes | Recheck identity before assigning a status to a successor |

## 4. Result Delivery

**Result.** Return the four counts, percent covered, reasons for unknowns, original order, values, failed rules and unmatched names. Explain why a sole failure triggers review.

**Rationale.** Check both measures against the original rule on both dates. Compare IDs, timestamps and the two row indexes. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

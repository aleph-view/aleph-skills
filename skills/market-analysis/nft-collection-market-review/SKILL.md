---
name: nft-collection-market-review
description: Compare NFT collection floor prices and rolling turnover over adjacent
  windows in native units and USD.
metadata:
  id: skill:nft-collection-market-review
  version: 1.0.0
  category: Market Analysis
---

# NFT Collection Market Review

## 1. Definition

### Core Capability and Objective

Which NFT collections saw both floors and trading volume recover in native units and USD?

Compare NFT collection floor prices and rolling turnover over adjacent windows in native units and USD.

### Applicability and Scope

Did a collection recover only in USD, or did its native floor and turnover also rise? A USD rise alone may reflect exchange rates.

### Research Subject

One historical chart per available collection ID. Confirm each ID and native denomination before comparison. Compare direction within a series across dates, never nominal floors across currencies.

### Input Parameters

Supply `--ids ID,ID --start UNIX_SECONDS [--days 7] [--unavailable ID,ID]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Floors may be thin or stale. Outstanding supply, wash trades, venue coverage and realizable exit prices remain unresolved.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.nfts.market_chart` | NFTs Collection Historical Chart Data by ID | Floor and rolling volume in both denominations | id, days as a string | Collection and timestamp per series |

Select enough history to cover two closed windows starting at UTC midnight. Keep every requested ID in --ids. If a chart could not be retrieved, list that ID in --unavailable, cite the failed lookup or evidence gap and leave its row unknown. Supply only the available charts in the original order. Never replace a failed ID or shrink the denominator. If the ID is uncertain, match the exact platform and collection contract to the provider ID before an authorized correction. Record the original failure separately. A web slug or ticker cannot verify the mapping. Request days as a string and verify actual daily coverage. For each day take the latest timestamp in the union of all four series. Require all four marks there. Use the median across days in each window to reduce isolated floor effects.

Verify the collection chart entitlement before choosing the comparison set. Lower-tier coin tickers cannot replace NFT collection history.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | floor_price_native, floor_price_usd, h24_volume_native, h24_volume_usd | Read the like-named value from each row at timestamp_ms |
| Derived | Window level | Median of the last matched observation each day | Native or USD. Never add overlapping rolling volumes |
| Derived | Change | 100 × (later median / prior median − 1) | Percent, undefined at a zero prior median |

> **Note** A missing leg leaves the collection unknown. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:nft-collection-market-review/scripts/analyze.py` | Compare NFT collection floor prices and rolling turnover over adjacent windows in native units and USD. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run nft-collection-market-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Confirmation | Did activity support the rebound? | Look for strict increases in all four medians | A USD rise alone may reflect exchange rates |
| Coverage review | Which collections can be compared? | Check every daily close across both windows | A missing leg leaves the collection unknown |

## 4. Result Delivery

**Result.** For each collection, show the four median changes and paired day counts. Identify broad increases, declines, flat or divergent measures and unknowns with missing days. The mixed_or_flat group includes every complete panel without four increases. Highlight a uniform decline separately.

**Rationale.** Look for strict increases in all four medians. Check every daily close across both windows. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

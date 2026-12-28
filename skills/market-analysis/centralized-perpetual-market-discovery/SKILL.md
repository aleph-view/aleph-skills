---
name: centralized-perpetual-market-discovery
description: Rank recently traded perpetual contracts by reported open interest on
  a fixed set of centralized exchanges and flag their funding signs.
metadata:
  id: skill:centralized-perpetual-market-discovery
  version: 1.0.0
  category: Market Analysis
---

# Centralized Perpetual Market Discovery

## 1. Definition

### Core Capability and Objective

Build a shortlist for one underlying on named centralized exchanges. Identify which native contracts lead the returned page by reported open interest (OI) and show each indicative funding sign.

### Applicability and Scope

Which five perpetual contracts warrant a closer look? Which shortlisted contracts show a negative funding indicator? Use one saved page and keep each contract separate, including multiple quotes at the same exchange.

### Research Subject

One coin ID, exchange ID, exact native symbol and perpetual contract type. The supported venues are Bybit (`bybit`), Bitget (`bitget_futures`) and HTX (`huobi_dm`). Exclude other exchanges and venue aggregates.

### Input Parameters

Choose a single coin ID and any subset of the supported venues before examining ranks. Default to all three, five results and trades in the five minutes ending at receipt. Set a different positive trade age in seconds when warranted and disclose it.

### Capability Limits

Last trade time only measures trade recency. OI and funding lack independent observation clocks. Use the reported OI ordering as a discovery screen. Verify units and product terms separately before comparing economic exposure. The indicator has no settlement period here. Neither hourly carry, persistence nor paid funding follows from its sign.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.tickers` | Derivatives Tickers List | Perpetual contract identity, reported OI, indicative funding and last trade | coin_ids, contract_type, order, page, per_page | One contract on one venue at retrieval |

Use `search_datasets` and `load_resource(id="data:market.derivatives.tickers")`. Reuse a matching receipt. Otherwise check the current price and authorization before one `query_data` REST request with `dataset_id="data:market.derivatives.tickers"`, a fresh request UUID, `presentation="saved"` and parameters `{"coin_ids":"bitcoin","contract_type":"perpetual","order":"open_interest_desc","page":1,"per_page":100}`. Replace bitcoin with the selected coin ID. Stop on denial or unknown cost.

Read the full `result.tickers` through `read_result` cursors. Check the original request and row identities because saved parameters can include default exchange and asset filters. Disclose any actual upstream filtering. A full first page leaves later contracts unobserved. Local cursors recover the saved page only.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Contract | coin_id, exchange_id, symbol, contract_type, expired_at | One unexpired perpetual with no expiry. Reject duplicate keys. |
| Derived | Trade age | Receipt time in Unix seconds minus last_traded_at | Seconds. Exclude future, missing or stale trades. |
| Native | Open interest | open_interest | Nonnegative reported units. Preserve zero and exclude missing OI. |
| Derived | Funding sign | Compare funding_rate with zero | Positive, negative, flat or unknown. Missing rates leave the OI rank intact. |

> **Note** Report OI in source units. A recently traded contract can still carry an older OI observation.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:centralized-perpetual-market-discovery/scripts/review.py` | Rank the selected contracts, record exclusions and show funding signs and ties. |

> **Note** Use `run_python` with this `script_path`, the saved ticker `result_id`, `args=["--coin","bitcoin","--top","5"]` and `presentation="saved"`. Repeat `--venue ID` for a subset and set `--age-s N` only to override trade age. For local replay run `python3 scripts/review.py <saved-document.json> --coin bitcoin --top 5` with the original result ID as file stem. Read the JSON from `result.stdout`.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Contract shortlist | Which contracts lead by OI? | Sort eligible reported OI descending, then exchange ID and symbol ascending. Flag ties across the cutoff. | Rank describes only eligible returned contracts. Missing venues or stale rows can change the order. |
| Funding exceptions | Which shortlisted contracts have negative rates? | Filter the shortlist by signed indicator, retaining the unknown count. | A negative sign warrants a settlement check. Different intervals prevent rate magnitude comparisons. |

## 4. Result Delivery

**Result.** Give the ordered native contracts, reported OI and funding signs. State the venue set, page, retrieval time, trade-age limit and eligible count. Distinguish a short list, an empty sample and a failed query.

**Rationale.** Keep source and calculation IDs, original row numbers, trade times, excluded counts and any ties. State whether further pages could matter. On a requested repeat, compare only matching scopes and keep the prior baseline if the current read fails.

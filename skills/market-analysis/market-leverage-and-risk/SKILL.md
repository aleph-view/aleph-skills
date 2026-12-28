---
name: market-leverage-and-risk
description: Test whether rising perpetual open interest coincides with a chosen funding
  sign across matched contracts and whether the signal depends on one venue.
metadata:
  id: skill:market-leverage-and-risk
  version: 2.2.0
  category: Market Analysis
---

# Market Leverage and Risk

## 1. Definition

### Core Capability and Objective

Assess how broadly reported exposure rises alongside positive or negative funding. Test whether a majority remains after removing each venue in turn. This distinguishes a cross-venue pattern from one dominated by contracts at a single exchange.

### Applicability and Scope

Does a majority of matched perpetuals show rising open interest (OI) alongside positive funding? Would that conclusion survive excluding any single venue? Use two dated snapshots and an identical selection. One snapshot supplies a baseline only.

### Research Subject

One coin ID. Match exact exchange ID, native symbol, perpetual type and index ID within Bybit (`bybit`), Bitget (`bitget_futures`) and HTX (`huobi_dm`). Exclude all other venues and aggregates. Use the same version and field for each contract. Exclude any known product change. Without independent confirmation of unchanged terms and units, limit the comparison to movements in the reported field.

### Input Parameters

Choose a coin and observation interval. Default to positive funding and a five-minute trade age limit per receipt. Select negative funding for the opposite case. For a closed day require contemporaneous snapshots at both endpoints. With other collection times, state the actual elapsed interval separately and leave an unsupported requested horizon open.

### Capability Limits

This measures contract participation. Rising OI in reported units can reflect price changes. A funding sign describes the later indication only. Neither signal establishes an account leverage multiple, a liquidation, a cash payment or a directional position. Any forced-selling question requires independent priced executions with affected sides.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.tickers` | Derivatives Tickers List | Reported contract OI, funding indicator, index, native symbol and last trade | coin_ids, contract_type, order, page, per_page | One derivatives contract per exchange at retrieval |

Find the dataset with `search_datasets` and inspect `load_resource(id="data:market.derivatives.tickers")`. Reuse compatible saved documents. After checking authorization and price, use `query_data` with REST, `dataset_id="data:market.derivatives.tickers"`, a fresh request UUID, `presentation="saved"` and `{"coin_ids":"bitcoin","contract_type":"perpetual","order":"open_interest_desc","page":1,"per_page":100}`. Replace bitcoin with the selected coin ID. Each new snapshot costs a separate read. Stop on denial or an unknown price. A second immediate query cannot recover a missing historical endpoint.

Read both complete `result.tickers` pages via `read_result` cursors. Check original query filters separately from saved defaults. Require identical selection parameters in the original requests and the two saved pages. Use distinct request IDs for different times. Verify individual contracts and filter to fresh trades at each receipt. A full page may omit additional contracts. Never combine ranks across pages or sum unlike units.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Matched contract | coin_id, exchange_id, symbol, contract_type, index_id, last_traded_at | Require a unique perpetual key, no expiry and a strictly advancing trade clock. |
| Derived | OI change | Later open_interest minus earlier open_interest | Compare nonnegative values within each contract. Keep zero valid. |
| Derived | Joint breadth | 100 × count with rising OI and the requested current funding_rate sign / matched contracts with valid current rates | Percent of eligible contracts. Zero rates stay in the denominator. |
| Derived | Venue sensitivity | Recompute the same fraction excluding each venue | Strict majority requires more than half of at least two contracts across at least two venues. |
| Derived | Index change | 100 × (later index / earlier index − 1) | Percent when both prices are positive. A rising index can contribute to notional growth. |

> **Note** Keep missing OI, missing funding, stale trades and unmatched identities separate. Zero usable observations yield an undefined share. Trade clocks do not timestamp the OI or the funding update.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:market-leverage-and-risk/scripts/analyze.py` | Match saved snapshots, measure joint breadth, test each venue exclusion and retain price counterevidence. |

> **Note** Call `run_python` with this `script_path`, the later saved `result_id`, `args=["--coin","bitcoin","--previous","EARLIER_RESULT_ID","--sign","positive"]` and `presentation="saved"`. Use `--age-s N` for a different trade age. Read `result.stdout` as JSON. Locally save each original document as its result ID with a .json suffix in one directory. Run `python3 scripts/analyze.py LATER_RESULT_ID.json --coin bitcoin --previous EARLIER_RESULT_ID --sign positive`.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Joint expansion | Is positioning broad on the selected side? | Count rising OI with the chosen funding sign among contracts with both readings. Compare with half of those contracts. | A minority leaves broad expansion unsupported even if some contracts show large OI increases. |
| Venue sensitivity | Could one exchange drive the majority? | Check the base result and every single-venue exclusion. Require all three venues for the full test. | A lost majority identifies venue dependence. Missing venues leave robustness open. |
| Revaluation check | Could rising prices explain the signal? | Count rising and unobserved indices among joint observations and inspect contract terms. | Price changes temper any inference about growth in native positions. |

## 4. Result Delivery

**Result.** Give the joint count, eligible denominator and share, the majority verdict and each venue exclusion. State the actual observation times, missing records, eligible venues and any price counterevidence. Leave unsupported liquidation and leverage claims open.

**Rationale.** Retain both result IDs, calculation ID, original filters, full contract keys, row numbers, clocks and exclusions. Report only the common sample. On a requested repeat keep the last comparable baseline through failed or mismatched reads.

---
name: onchain-perpetual-market-structure
description: Check whether one Hyperliquid USD perpetual trades inside a stated band
  around its reported index. Measure the signed premium or discount and disclose what
  the ticker cannot show about depth.
metadata:
  id: skill:onchain-perpetual-market-structure
  version: 1.0.0
  category: Market Analysis
---

# Onchain Perpetual Market Structure

## 1. Definition

### Core Capability and Objective

Measure a Hyperliquid perpetual's contract price relative to its reported index. Test whether the price lies inside a symmetric tolerance band and retain the trade clock.

### Applicability and Scope

Is BTC-USD within 20 basis points of its index? How narrow could the tolerance be before the observation falls outside it? Use one identified ticker and a positive reference price.

### Research Subject

One Hyperliquid USD perpetual identified by the exchange, exact symbol, coin ID and native base or index ID. Exclude dated, expired, ambiguous and builder-prefixed instruments. Require a matching base-USD symbol and a common quote basis.

### Input Parameters

Supply the coin ID, native symbol and tolerance in basis points (bp). Default to a 20 bp screening band and a trade within the preceding hour. These are screening choices, not thresholds for market stress. State any overrides.

### Capability Limits

The ticker price and index can update asynchronously. Last trade time cannot date the index. Neither field supplies the settlement mark, an executable quote or an order book midpoint. A spread without bid and ask quantities cannot establish buy-side or sell-side depth. Any midpoint-depth question needs a synchronized two-sided book with prices and sizes.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.tickers` | Derivatives Tickers List | Exact exchange, coin, native symbol, contract type, price and index | coin_ids, contract_type, order, page, per_page | One contract per exchange |
| `market.derivatives.exchange_details` | Derivatives Exchange Data by ID | Alternative single-exchange ticker list with base, quote, last price and index | id, include_tickers | One exchange snapshot and one row per returned ticker |

Use `search_datasets` and `load_resource` on the selected ID with the `data:` prefix. Reuse a matching saved page. Otherwise check authorization and cost before one `query_data` REST call with the exact prefixed dataset ID, a new request UUID and `presentation="saved"`. Stop at denial or unknown cost.

For the coin page use `{"coin_ids":"bitcoin","contract_type":"perpetual","order":"open_interest_desc","page":1,"per_page":100}` with the selected coin. Select `exchange_id="hyperliquid"` by row. For an existing venue page use `{"id":"hyperliquid","include_tickers":"unexpired"}` and confirm `result.exchanges`. Use one path per measurement. Read all of `result.tickers` via `read_result` cursors and verify original filters against row identities. Saved defaults can differ from the actual request. A missing contract on a single page leaves availability open.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Contract and benchmark | price or last, index, last_traded_at or last_traded | Positive prices in the same quote, Unix trade seconds. |
| Derived | Signed index gap | 10000 × (contract price − index) / index | Basis points. A negative value means a discount. The absolute gap is the minimum inclusive band. |
| Derived | Tolerance | Index ± index × band in bp / 10000 | Both endpoints are inclusive. Use unrounded values. |
| Native | Context | basis and spread, or index_basis_percentage and bid_ask_spread | Keep source fields and units. The exchange basis field is a percentage. Avoid unsupported spread conversions. |

> **Note** Recompute the signed gap directly. Preserve any discrepancy with the reported basis. Different price inputs or update clocks can explain it. A band around an index and depth around a midpoint answer different questions.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:onchain-perpetual-market-structure/scripts/review.py` | Validate a unique contract and recency, compute the signed gap and test both boundaries. |

> **Note** Call `run_python` with this `script_path`, the saved `result_id`, `args=["--coin","bitcoin","--symbol","BTC-USD","--band-bps","20"]` and `presentation="saved"`. Set `--age-s N` to change the trade-age limit. Read `result.stdout` as JSON. Replay locally with `python3 scripts/review.py RESULT_ID.json --coin bitcoin --symbol BTC-USD --band-bps 20` using the original result ID as file stem.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Price alignment | How far from the index is the contract? | Compare the signed price gap with zero and retain the quoted basis separately. | A discount at retrieval cannot establish persistent mispricing. |
| Tolerance test | Is the contract within a chosen band? | Compare with the two index boundaries and show the absolute gap for sensitivity. | A tighter band may reverse the result. A wide spread or stale trade limits any execution inference. |

## 4. Result Delivery

**Result.** Give the exact contract, price, index, signed gap, lower and upper prices and band verdict. State whether book depth is observed and leave unpriced liquidity questions open.

**Rationale.** Retain source and calculation IDs, source row, quote, retrieval and trade clocks. Report any assumption about price units, missing fields and disagreement with the source basis. Reject stale prices and unresolved identities. Use comparable future receipts only for a requested repeat.

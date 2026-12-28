---
name: funding-basis-and-open-interest
description: Examine perpetual funding, dated futures basis and changes in matched
  open interest for a major coin or altcoin. Assess what positioning evidence can
  explain about a spot move.
metadata:
  id: skill:funding-basis-and-open-interest
  version: 1.1.1
  category: Market Analysis
---

# Funding, Basis and Open Interest

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Determine how derivatives were priced across venues and whether comparable observations support a change in outstanding positions during the coin’s spot move.

### Applicability and Scope

Use for “Was funding positive across venues?”, “Did the futures curve steepen?” or “Did open positions grow as spot rallied?” Separate perpetual swaps from dated futures. A single cross-section can answer pricing questions.

### Research Subject

One verified underlying asset ID. Identify each contract by exchange ID, symbol and expiry for dated futures. Check product terms, quote, multiplier and unit before interpreting magnitudes or matching positions through time.

### Input Parameters

Supply the coin ID, requested contract types, UTC observation window and any dated receipts. For a funding question select perpetuals, for a curve select futures, and for a full review fetch both separately. Default to up to three consecutive 100-row pages per type ordered by descending open interest (OI), stopping at a short page. Historical cutoffs require contemporaneous evidence. An OI change requires a comparable prior snapshot or a provider change for that horizon.

### Capability Limits

An OI level describes outstanding positions. USD notional can increase on price revaluation alone. Open positions have both a long and a short side. Attributing forced closure, net directional buying or realized funding payments requires additional trade, liquidation or settlement evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.tickers` | Derivatives Tickers List | Returns funding, index and contract price, raw basis, OI, turnover, expiry and last trade time. | No required parameters | One reported contract on one venue per ticker snapshot |

Load `load_resource(id="data:market.derivatives.tickers")`. Call `query_data(method="rest", dataset_id="data:market.derivatives.tickers", params={"coin_ids":<ID>,"contract_type":"perpetual","order":"open_interest_desc","per_page":100,"page":1}, presentation="saved")`. For dated futures use `contract_type="futures"`. Read `result.tickers` and check the actual row-level coin, type, venues and any effective query filters. Collect each series within ten minutes. For a past cutoff use receipts collected in the preceding hour.

Use the aggregate for a provider-wide OI question or full review when available, and spot history when the user relates positioning to a spot move.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.underlying_markets` | Derivatives Underlying Assets List with Data | Returns aggregate USD OI and provider-reported changes across contract types. | No required parameters | One underlying per current market snapshot |
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Returns sampled USD spot prices for the coin and a comparator. | `id` — coin ID, `vs_currency` — quote currency, `from` and `to` — UTC range bounds in Unix seconds | One timestamp per coin and series |

Load each selected `data:<ID>` and save its REST query. For the aggregate use `coin_ids=<ID>`, `underlying_type=coin` and select the matching `result.underlyings` row. If access is unavailable, use the eligible contract observations. For spot use each coin ID, `vs_currency=usd` and identical bounds, reading `result.prices`.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Perpetual funding | `tickers[].funding_rate` | Provider-quoted rate per contract. For magnitudes establish units and settlement interval. |
| Derived | Funding breadth | Count positive, zero and negative nonmissing `funding_rate` across eligible perpetual contracts, with missing count separate | Counts with valid-contract denominator and venue coverage |
| Native | Dated quote, index and raw basis | `tickers[].price`, `index`, `basis`, `expired_at` | Provider price, index, quoted basis and UTC expiry. Confirm price/index units. |
| Derived | Futures premium and slope | `premium = 100 × (price/index − 1)`. Compare `premium[far] − premium[near]` for matched-specification legs. | Percent premium to index and far-minus-near percentage points |
| Native | Contract and underlying OI | `tickers[].open_interest`, `underlyings[].open_interest`, `underlyings[].open_interest_change_percentage_1h`, `underlyings[].open_interest_change_percentage_24h` | Contract value in reported units, provider aggregate USD and horizon-specific percent changes |
| Derived | Matched contract change | `OI1 − OI0` and, for positive prior OI, `100 × (OI1/OI0 − 1)` from paired `open_interest` readings | Reported units and percent. Count increases, decreases and unchanged usable pairs. |
| Derived | Index-adjusted change | `100 × ((OI1/index1)/(OI0/index0) − 1)` | Percent change in a quantity proxy only for a documented linear USD-notional contract with compatible units |

> **Note** Keep eligible rows traded in the hour before their receipt. Dated contracts require a future expiry at collection. Deduplicate by contract key, retaining the latest trade. For changes require strictly ordered collections and trade times. Compare price and index only in compatible units with positive denominators. A current aggregate can cover contracts outside the sample. Cite its date and horizon separately.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:funding-basis-and-open-interest/scripts/positioning.py` | Filter one contract type, count funding signs, match prior OI, compare supported futures legs and read optional aggregate OI. |

> **Note** Call `run_python(script_path="script:funding-basis-and-open-interest/scripts/positioning.py", result_id=<saved first-page result_id>, args=["--coin",<ID>,"--type","perpetual"], presentation="saved")`. Append `--page <result_id>` for each additional page, `--prior-page <result_id>` for each earlier page starting at one, and `--as-of <Unix seconds>` for a historical cutoff. Use `--underlying <result_id>` for the aggregate, or use it as the primary receipt with just the coin and optional cutoff. Decode the saved `result.stdout`.

Only with verified product specifications, supply `--linear-usd-oi <exchange_id> <symbol>` for the adjusted proxy, or in futures mode `--curve <exchange_id> <near_symbol> <far_symbol>` for comparable legs traded within five minutes of each other. Preserve the specification source alongside the calculation.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Compare funding | Is long carry expensive or becoming more widespread? | Report signs across valid perpetuals and venue count. For levels or changes compare the same rate unit, settlement interval and a dated baseline. | Sign breadth describes this contract sample. A rate without a verified interval cannot support an annualized cost comparison. |
| Inspect the curve | Are later futures at a higher premium? | Match venue, product terms and times for near/far legs, then compare premiums. To claim steepening, compare the same legs or comparable tenors at a second observation. | A single positive slope establishes the curve shape at that observation. Differing quote units or maturity rolls can distort changes. |
| Test position expansion or contraction | Did outstanding positions increase along with spot? | Compare like contracts and units at both ends. Show raw OI beside spot/index movement and any verified quantity proxy. Compare separately with a contemporaneous provider aggregate. | A stable adjusted proxy with higher USD OI supports revaluation. A falling matched sample can reflect closure, roll or expiry. A single snapshot gives levels only. |

## 4. Result Delivery

**Result.** Identify the coin, contract type, time span and venues. Give funding breadth, the requested maturity comparison or matched OI changes. Distinguish the observation for each contract from any provider-wide figure.

**Rationale.** Give collection and trade times, eligible and comparable contract counts, missing rates or OI, contract units, raw readings and calculation receipts. Cite specifications for unit-sensitive comparisons. When relating findings to spot, date its actual endpoints and state which part of the positioning question remains open.

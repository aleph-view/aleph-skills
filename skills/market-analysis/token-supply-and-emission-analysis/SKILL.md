---
name: token-supply-and-emission-analysis
description: Compare circulating, total and maximum token supply. Measure net issuance
  and inflation over a selected period and test mint, burn or float changes against
  chain evidence.
metadata:
  id: skill:token-supply-and-emission-analysis
  version: 1.0.0
  category: Market Analysis
---

# Token Supply & Emission Analysis

## 1. Definition

### Core Capability and Objective

How much supply exists, how much circulates, and what explains the change? Reconcile the stocks before attributing issuance or destruction.

### Applicability and Scope

Use for a listed coin or a verified deployment. For example, “How much of the cap is issued?” or “Did the circulating supply increase because new tokens were minted?” A future vesting calendar requires separate schedule evidence.

### Research Subject

Resolve the market ID and base unit first. For a deployment record chain, full contract or mint, decimals and effective dates. Keep native, bridged and wrapped supplies separate. Check migrations, redenominations, proxy upgrades and rebases before comparing observations.

### Input Parameters

Take the asset, measure and optional UTC window, scope, comparison interval and cadence. Honor user choices. Default to a current snapshot. For a change with no period, ask for the period. For a one-off comparison fetch historical boundaries. For scheduled checks preserve the first dated observation as baseline and compare consecutive matched cutoffs only. Report missed runs and actual elapsed time.

### Capability Limits

One snapshot cannot prove inflation. An unknown cap may reflect missing evidence. A non-circulating wallet label cannot establish beneficial ownership. Missing historical access leaves a snapshot-only answer. A chain-specific stock cannot establish global supply.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Current stocks and source time | vs_currency (usd by default), ids | Coin per snapshot |
| `market.coin_charts.total_supply_range` | Total Supply Chart within Time Range by ID | Historical issued stock | id, from, to | Coin and timestamp |
| `market.coin_charts.circulating_supply_range` | Circulating Supply Chart within Time Range by ID | Historical public float | id, from, to | Coin and timestamp |
| `market.coins.supply_breakdown` | Coin Supply Breakdown by ID | Non-circulating balances and anomaly flags | id | Asset and wallet |
| `ethereum.eth_get_logs` | Ethereum eth_getLogs | Candidate mint or burn events | filter with address, topics and block bounds | Contract log |
| `solana.get_token_supply` | Solana getTokenSupply | Check a mint balance | mint, commitment | Mint and slot |

Find the selected ID with `search_datasets` and inspect its `data:` contract and price with `load_resource`. Reuse compatible saved results. For new authorized reads use `query_data` with method `rest` and presentation `saved`. Inspect complete results via `read_result`. A single coin request can use `{"ids":"bitcoin","vs_currency":"usd"}`. On a multi-coin page select one exact row ID and preserve the original query. Receipt defaults alone cannot establish a filter. Request enough history to include both endpoints and align on the coarser observation grid. Supply breakdown and charts may require higher access tiers.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Stocks | coins[].circulating_supply C, total_supply T, max_supply M, last_updated | Tokens at source time, cap as reported |
| Native | History | supply[].timestamp_ms, supply | UTC milliseconds and token units |
| Derived | Float and issued shares | 100 × C / T and 100 × T / M | Percent of total and maximum respectively |
| Derived | Reported headroom | M − T, only for comparable totals and a known cap | Tokens below the reported cap |
| Derived | Net issuance and inflation | T(end) − T(start), divided by T(start) × 100 for the rate | Tokens and period percent. Repeat with C for float growth |
| Derived | Unexplained change | Net issuance − verified mint + verified burn − signed rebase and migration adjustments | Same deployment, units and interval |

> **Note** Use positive denominators and matching units. Preserve nulls and actual zeros. Compare percentages in percentage points. Never sum stocks or infer annual inflation from an unspecified period.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:token-supply-and-emission-analysis/scripts/analyze.py` | Validate one market snapshot or compute exact endpoint changes for one supply series. |

> **Note** Use `run_python` with this script_path, result_id and args `["--asset","bitcoin"]`. For each historical receipt append `["--window-ms","1704067200000","1704153600000"]` with the selected boundaries. For repeated current snapshots append `["--previous","<earlier result ID>"]` to compare actual source times. Leave it out for the baseline. Locally use `aleph skill run token-supply-and-emission-analysis analyze.py results/<result_id>.json --asset bitcoin` after replacing the placeholder. Keep earlier files in the same folder. Decimal outputs are strings. Review chain evidence separately.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Stock reconciliation | How much can still be issued? | Check C ≤ T ≤ M when comparable. Compare M − T with documented cap policy | Resolve stale snapshots and mutable caps before interpreting headroom |
| Float attribution | Did a release expand supply? | Compare C and T changes across identical boundaries and inspect wallet balances with anomaly flags | Flat T and higher C can reflect reclassification or distribution. Check source revisions and release receipts |
| Issuance audit | Did a burn offset minting? | Decode verified contract events in (start block, end block], deduplicate by chain, transaction hash and log index, check successful canonical receipts and independently supplied boundary balances | Zero-address logs need contract semantics. Buybacks and dead-address transfers alone do not establish destruction. For a Solana mint use supplies[].balance_tokens and context[].slot. Leave attribution open when verification is missing |

## 4. Result Delivery

**Result.** Give the asset, scope, dates, token stocks, applicable changes and what can be attributed. Identify missing boundaries and conflicting figures.

**Rationale.** Show the numerator and denominator, timestamps, receipt IDs and any verified transaction references. Explain coverage, anomalies, revisions and alternative explanations.

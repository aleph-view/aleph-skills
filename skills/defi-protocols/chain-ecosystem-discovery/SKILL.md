---
name: chain-ecosystem-discovery
description: Screen networks by reported trading volume for a shared native asset
  on verified DEX deployments. Show each network's coverage, share of the observed
  volume and reliance on one trading pair.
metadata:
  id: skill:chain-ecosystem-discovery
  version: 1.1.0
  category: DeFi Protocols
---

# Chain Ecosystem Discovery

## 1. Definition

### Core Capability and Objective

Compare one exchange protocol across networks using a shared native asset. Rank the markets on a single volume-sorted page after checking venue identities, freshness and distinct pairs.

### Applicability and Scope

Which network has the most reported volume in the eligible ticker sample? Does the sample contain several pairs per network or depend on a single market? Does a tighter trade age limit leave enough observations to compare?

### Research Subject

Choose one coin ID and one deployment of the same DEX version per EVM network. Verify each chain ID, market ID, exact market name, native currency and the protocol's zero-address convention against official records. Verify the asset side against both address and coin ID. A common symbol alone is insufficient.

### Input Parameters

Use the requested networks and a timezone-aware cutoff. Default to page 1, descending volume and a maximum trade age of 24 hours at retrieval. State defaults. Specify a shorter trade age when needed. Keep the verified mapping with the evidence.

### Capability Limits

Only tickers on the selected page qualify. The exchange's currency pairs may differ by network. A ticker may aggregate pools. The provider can refresh reported values at different times even with a common fetch timestamp. The results cannot establish total network or venue activity, synchronized trading windows, execution quality, TVL, growth or net flows. A historical comparison needs separate matched observations.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.tickers` | Coin Tickers by ID | Venue IDs, pair addresses, coin IDs, USD volume, source clocks and quality flags | id, order, page, dex_pair_format | Ticker on a ranked page |

Use `search_datasets` and `load_resource` with the `data:` prefix. Prefer a matching saved page. Check permission and cost before a new `query_data` REST read. Set the coin ID, order `volume_desc`, chosen page and dex_pair_format `contract_address`. Omit exchange filters. Use a fresh request ID and saved presentation. Inspect the full result using `read_result`. Stop on denied access or unknown cost. Avoid combining separately fetched pages.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Venue identity | market.identifier and market.name | Map to the independently verified chain ID |
| Native | Pair identity | base, target, coin_id and target_coin_id | Native currency on either side and the other contract |
| Native | Quality and time | is_stale, is_anomaly, last_fetch_at, timestamp and last_traded_at | Explicit false flags and timezone-aware clocks |
| Native | Reported turnover | converted_volume.usd | USD in the ticker's reported period |
| Derived | Network sample | Sum eligible ticker USD for one verified venue | Rank descending with ties |
| Derived | Sample share | Network sample divided by positive total across eligible venues, multiplied by 100 | Percent |
| Derived | Pair concentration | Largest eligible pair divided by positive network sample, multiplied by 100 | Percent within that venue's observed markets |

> **Note** Require a common last_fetch_at within 15 minutes of retrieval. Apply the trade age limit to both the ticker timestamp and the last trade. Exclude unknown or failed flags and missing clocks. Report trades timestamped after the fetch. A common fetch does not prove simultaneous trades. Reject conflicting native asset IDs, reversed duplicates or ambiguous duplicate pairs. Leave absent networks unranked.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:chain-ecosystem-discovery/scripts/analyze.py` | Validate native-asset ticker evidence, rank eligible venue samples and calculate concentration. |

> **Note** Use `run_python` with the script ID as script_path, the saved page ID as result_id and options as strings in args. Set `--asset COIN_ID --as-of ISO_TIMESTAMP`. Repeat `--venue CHAIN_ID MARKET_ID MARKET_NAME` once per verified deployment. Pass each full name as a single argument. Optional flags include `--page NUMBER --trade-age-minutes MINUTES`. For the CLI put the saved receipt path before the options. Parse JSON from stdout and check exit status. Indexes refer to zero-based rows of result.tickers.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Volume ranking | Which networks lead this sample? | Compare the USD fields with a common fetch and list excluded tickers | Page selection can omit active markets. A missing network has unknown turnover |
| Breadth check | Is the ranking diversified? | Report pair count, largest pair share and counter contracts | A single observed pair makes the result specific to that market |
| Freshness check | Is the comparison robust? | Repeat at a shorter trade age and inspect stale or delayed tickers | Fewer than two eligible networks leaves no comparison |

## 4. Result Delivery

**Result.** Give the scoped ranking, USD amounts, shares, distinct pair counts and concentration. Identify missing networks, exclusions and any sensitivity to trade age.

**Rationale.** Cite the dataset, receipt, retrieval and fetch times, venue mapping and supporting identity records. Show the native side and counter contract for each decisive row. Explain trading time differences, selection effects and why a sample leader may differ from the ecosystem leader.

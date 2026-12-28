---
name: single-asset-research
description: Research one major coin or altcoin across exchanges. For a name alone,
  verify its identity and measure relative returns and trading volume. Follow a specific
  question or saved discovery result into the relevant methods. A comprehensive review
  also covers spot liquidity, events and derivatives.
metadata:
  id: skill:single-asset-research
  version: 1.0.0
  category: Market Analysis
---

# Research a Major Coin or Altcoin

## 1. Definition

### Core Capability and Objective

Explain what changed for one coin, over which period, and which observations support the explanation. For a coin name alone or “research this coin,” deliver its identity, relative performance and trading activity, then finish. An unexplained reading can be stated as an open question. When the user asks why the move occurred, investigate a dated lead. An explicit request for a full report covers all six methods below.

### Applicability and Scope

Use for questions such as “Did ETH outperform BTC this week, and did more dollars trade?” or “Why did this coin appear in yesterday’s trending screen?” The first uses two comparable USD histories. The second starts with the saved screening decision.

### Research Subject

Use the asset ID across sources. Confirm a name or symbol against the catalog. A contract lookup requires the exact asset platform and address. If several coins match or the identifiers disagree, present the candidates and resolve the identity before attributing observations.

### Input Parameters

Supply an asset name or symbol, a `coin_id`, or a `platform` and `contract_address` pair. For a discovery follow-up, supply the selected `coin_id` and the saved screening calculation’s `result_id` as `discovery_report`. Optional inputs are the question, UTC start and end, and benchmark coin IDs. Default to USD, seven days ending at the last completed UTC hour, and a trailing 24h view. Use BTC as the default benchmark and ETH for BTC. Honor a requested peer, a verified peg’s target or a wrapped asset’s underlying.

### Capability Limits

Coin-wide traded value cannot identify buyers, wallets or activity in a particular pool. Those questions require a network, a token contract and pool- or trade-level observations. Historical valuation, venue liquidity and positioning each require evidence dated for the period under study.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.search_id_map.search` | Search Queries | Find candidate coin IDs by name or symbol in `coins`. | `query` — supplied name or ticker | One catalog match |
| `market.coins.details` | Coin Data by ID | Confirm ID, name, platform mappings and official links. | `id` — asset ID | One coin profile |
| `market.coins.details_by_contract` | Coin Data by Token Address | Confirm the coin for a platform-qualified contract. | `id` — asset platform ID, `contract_address` — address on that platform | One coin profile for that contract |
| `market.coins.markets` | Coins List with Market Data | Retrieve a dated quote, circulating cap, FDV and supply. Filter by the verified ID. | `vs_currency` — quote currency | One coin per snapshot |
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Read sampled prices, circulating caps and rolling 24h volumes for the target and any comparator. | `id` — coin ID, `vs_currency` — quote currency, `from` and `to` — UTC range bounds | One timestamp per metric series and coin |
| `market.coins.tickers` | Coin Tickers by ID | Read dated spot quotes, converted volume, spread and optional depth. | `id` — coin ID | One exchange pair per ticker |
| `market.news_insights.news` | Crypto News | Find dated articles linked to the coin and trace their claims to the original notice. | No required parameters | One article |
| `market.derivatives.tickers` | Derivatives Tickers List | Read funding, futures prices, index and open interest for the verified underlying. | No required parameters | One exchange contract per snapshot |
| `market.derivatives.underlying_markets` | Derivatives Underlying Assets List with Data | When available, check provider-wide open interest and its reported changes. | No required parameters | One underlying per snapshot |

Use `query_data(method="rest", dataset_id=…, params=…, as_file=true)` for the sources selected by the question. Reuse the target USD chart across price and activity, allowing one sampling interval before the earliest required boundary. Pass saved result IDs to the selected specialist’s registered script. A discovery follow-up reuses the original screening calculation.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Discovery evidence | Saved search rank, board timestamp, market context and displayed coin IDs | Search rank, dated market context and displayed membership |
| Native | Dated valuation | `coins[].market_cap`, `fully_diluted_valuation`, `last_updated` | USD and UTC for the selected market quote |
| Derived | USD and relative return | For each aligned series, `R = 100 × (prices[end].price / prices[start].price − 1)`. Relative gap = `R_coin − R_benchmark`. | % for each return, percentage points for the gap |
| Derived | Change in traded dollars | `volumes[t].volume_24h − volumes[t−1d].volume_24h` | USD difference between two rolling 24h readings one day apart. Give both amounts. |
| Derived | Turnover relative to cap | `100 × volumes[t].volume_24h / market_caps[t].market_cap` | % of circulating cap. Compare with prior daily readings, inspecting dollars and cap separately. |
| Derived | Venue share of observed turnover | `100 × sum(tickers[].converted_volume.usd for venue) / sum(tickers[].converted_volume.usd for eligible sample)` | % of dated, eligible base-side spot turnover |
| Native | Spot quote quality | `tickers[].bid_ask_spread_percentage`, `cost_to_move_up_usd`, `cost_to_move_down_usd` | Quoted spread (%) and USD depth in each direction for a 2% price move |
| Native / derived | Funding, futures premium and open interest | Perpetual `tickers[].funding_rate`; dated premium `100 × (tickers[i].price / tickers[i].index − 1)`; matched change `tickers[i,t].open_interest − tickers[i,prior].open_interest` | Funding in the provider’s quoted convention, futures premium (%), change in reported OI for a matched contract and unit |

> **Note** `t` is an actual observation at or before the cutoff. Match timestamps, currencies and contract units before comparing. Report missing readings or zero denominators as unavailable. Each volume observation already covers 24h. Summing adjacent hourly readings would count the same trades repeatedly.

## 3. Analysis Methods

Choose the scope from the user’s words before loading resources. “Research Ethereum” uses only the first three rows and ends after their results. “What drove Ethereum’s move?” adds the relevant evidence for an explanation. “Give me a comprehensive Ethereum report” uses all six. Load the selected Skills using `load_resource(id=…)` and pass the confirmed ID, UTC cutoff, comparison and applicable saved receipts.

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Identity and original selection · `skill:asset-identity-and-valuation` | Start any review or explain a saved discovery result. | For a board follow-up pass the screening calculation to the profile script with `--discovery`. Use the saved search rank and display limit. For older reports use the original rule recorded at that time. | “Why then?” ends at the scan and uses its rolling 24h. “Since then?” starts there. “Now?” uses the current window and dates the original reason separately. If the receipt or row is missing, leave admission unverified. |
| Relative performance · `skill:relative-returns-and-drawdowns` | Did the coin outperform? When did it diverge or recover? | Compare aligned USD returns, their gap, and sampled peak-to-trough drawdown over the same dates. | Give actual endpoints. A sampled chart can corroborate a move while the board remains the source for the original rolling return. |
| Trading activity · `skill:trading-volume-and-turnover` | Did trading increase? Why is turnover high relative to cap? | Compare current and prior-day rolling dollars, then compare volume/cap with valid daily readings over the prior week. | Higher dollars support increased activity. A smaller circulating cap can lift the ratio with flat or falling volume. Give the valid day count. |
| Spot venues · `skill:spot-liquidity-and-spreads` | Where was turnover concentrated and how deep were the quotes? | Compare volume shares within the eligible sample and representative pairs’ spread and two-sided depth. | State sample time, coverage and missing depth. Concentration identifies where trading was observed. |
| Event timing · `skill:news-and-event-impact` | Did an announcement precede a relative move? | Compare first public disclosure, effective time and onset of relative movement. Check the original notice and the benchmark. | A later announcement cannot explain an earlier onset through public disclosure. Overlapping timing alone leaves causality open. |
| Derivatives positioning · `skill:funding-basis-and-open-interest` | Did funding, futures pricing or positions change with spot? | Separate perpetual funding from dated futures premium. Compare OI for the same venue and contract across dated snapshots. | A single OI level gives no change. Price revaluation can raise USD OI even without more contracts. Quote the coverage and units. |

## 4. Result Delivery

**Result.** Lead with the answer for the verified coin, UTC period and comparator. For a price-and-activity question, give both returns, their gap in percentage points and the change between the two rolling USD volumes. For a discovery follow-up, identify the saved board, its cutoff and the selected row’s original rank and display status.

**Rationale.** Cite full source and calculation receipt IDs when saved, actual observation times, benchmark readings and the eligible sample size for the findings used. For an inline calculation give the source IDs and the script used. Separate contemporaneous evidence from later observations. Name any missing evidence that prevents a requested comparison or causal explanation.

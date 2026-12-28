---
name: news-and-event-impact
description: Investigate news about a major coin or altcoin. Use dated primary sources
  and benchmark returns to check whether an upgrade, listing or incident preceded
  a relative price move.
metadata:
  id: skill:news-and-event-impact
  version: 1.1.2
  category: Market Analysis
---

# News and Event Impact

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Determine what was publicly known about a coin by the cutoff, what stage an event reached, and whether its timing supports the proposed explanation for a price move.

### Applicability and Scope

Use for “Did the exchange listing explain this rally?” or “Had the upgrade happened when ETH started outperforming BTC?” Coin-tagged news supplies leads. An original announcement, governance record, execution record or incident notice establishes the claim its text actually supports.

### Research Subject

One verified asset ID and one documented milestone per event. Check relevance even when a coin is tagged. Group repeated coverage around the same original disclosure. A proposal, its approval and its implementation can have different dates and sources.

### Input Parameters

Supply a coin ID and the question. Use the requested UTC window and cutoff, otherwise the last seven days through the last completed UTC hour. News defaults to English, 20 items per page from page one. Honor the requested language. When testing a reaction, default to 24h on either side and the named benchmark or BTC (ETH for BTC). Adjust the horizon to available cadence and the question.

### Capability Limits

A headline alone supports a lead. A same-day publication without an hour may leave event ordering unresolved. Even a verified prior event and subsequent outperformance leave rival explanations open.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.news_insights.news` | Crypto News | Returns dated articles, links, publishers and related coin IDs. | No required parameters | One article on one page |

Load `load_resource(id="data:market.news_insights.news")`. Call `query_data(method="rest", dataset_id="data:market.news_insights.news", params={"coin_id":<ID>,"type":"news","language":"en","per_page":20,"page":1}, presentation="saved")` and inspect `result.articles`. Continue with like-for-like consecutive pages to the window start or a short page. Record the last page when coverage remains open. Distinguish a successful empty page from an access error.

Use these sources when locating an official notice without the feed or measuring a response to a dated event.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.details` | Coin Data by ID | Supplies the verified identity and official site links. | `id` — asset ID | One coin profile |
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Supplies target and comparator prices for the requested reaction windows. | `id` — coin ID, `vs_currency` — quote currency, `from` and `to` — UTC range bounds in Unix seconds | One timestamp per coin and series |

Load each selected `data:<ID>` and use the same saved REST call. For details query the coin ID with `tickers=false` and read `result.coins[].links.homepage`. For charts use `vs_currency=usd` and matching bounds for both coins, then read `result.prices`. Inspect the original notice at its URL or use a supplied copy with provenance. Record the relevant passage, publication time or date, stage and independently supported effective time.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Article and relevance | `articles[].posted_at`, `title`, `url`, `type`, `source_name`, `related_coin_ids` | Publication time, outlet, article type and candidate coin association |
| Derived | Distinct leads | Unique validated article URLs after removing tracking parameters among in-window news rows tagged with the verified ID | Count of leads. Independent confirmations require separate original evidence. |
| Native | Public and effective time | Primary notice’s publication date/time and its stated scheduled or evidenced effective time | UTC instant or date with its original precision, per milestone |
| Derived | Timing relative to movement | Compare the precision interval for first substantiated disclosure with the observed start/end interval of relative movement | Before, after or unresolved ordering |
| Derived | Pre/post excess return | Within each window, `100 × (P1/P0 − B1/B0)` from aligned target and benchmark `prices[].price` and `timestamp_ms` | Percentage points before or after the public or effective time |

> **Note** Do not assign a midnight publication time to date-only evidence. Compare complete windows outside the uncertain UTC day. Use the earliest substantiated public source available by the cutoff. An article’s timestamp and an event’s effective time answer different questions. Report actual price endpoints, sampling gaps and a missing side of a reaction window.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:news-and-event-impact/scripts/catalysts.py` | Filter and deduplicate dated leads, attach caller-verified event records and return eligible reaction windows. |

> **Note** Call `run_python(script_path="script:news-and-event-impact/scripts/catalysts.py", result_id=<first news result_id>, args=["--coin",<ID>,"--start",<Unix seconds>,"--end",<Unix seconds>], presentation="saved")`. Use string arguments, append `--page <result_id>` for further pages and decode `result.stdout`. If the feed fails, use a verified details receipt with `--feed-status access_unavailable` or `query_failed`. For a supplied primary-source-only review use `primary_sources_only`.

For each checked milestone append `--event` followed by a JSON string with `coin_id`, `claim`, `stage`, `source_url`, `published_at`, optional `effective_at` and optional `article_urls` drawn from the collected leads. Supported stages are `proposed`, `approved`, `scheduled`, `executed`, `announced` and `reported_incident`. A URL supplied to the script records the analyst’s verification. Inspect the source first. Set `--reaction-hours` to change the horizon. For returned windows, use `script:relative-returns-and-drawdowns/scripts/performance.py` with the target chart, `--coin`, `--start`, `--end` and `--benchmark <ID> <chart result_id>`.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Verify the claim and stage | Did a listing, upgrade or incident actually happen? | Trace the headline to the original public text. Check the asset, earliest disclosure, stated stage and any separate execution evidence. | A published schedule supports a planned event. Actual implementation needs evidence of completion by the cutoff. |
| Check the proposed cause | Did the news precede the coin-specific move? | Compare disclosure and effective times with the observed relative move. Measure before/after returns for the coin and benchmark using matched endpoints. | A move predating public disclosure weakens that explanation. Same-interval observations leave ordering unresolved. A market-wide move weakens the coin-specific interpretation. |
| Report partial coverage | Was there a verified catalyst when the news feed was empty or inaccessible? | Check accessible primary notices, list the languages/pages or sources reviewed, and distinguish unverified leads from supported milestones. | Give the strongest claim established by those sources. An inaccessible feed cannot establish that no event occurred. |

## 4. Result Delivery

**Result.** Give the claim, documented stage and whether the sequence supports the suggested explanation. If no event is verifiable, state the coverage and any outstanding lead.

**Rationale.** Cite the original URL and publication precision, effective time when supported, coin and benchmark observations with actual UTC intervals and source/calculation receipts. Identify the missing record or finer observation that would resolve a material uncertainty.

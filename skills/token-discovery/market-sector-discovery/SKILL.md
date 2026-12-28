---
name: market-sector-discovery
description: Discover active crypto sectors in the top 100 by rolling 24-hour USD
  volume. Compare market cap performance, trading volume, turnover and sector rotation.
  Find emerging leaders and check whether a rally is broad or concentrated.
metadata:
  id: skill:market-sector-discovery
  version: 1.5.0
  category: Token Discovery
---

# Market Sector Discovery

## 1. Definition

### Core Capability and Objective

Identify sectors worth investigating, explain what changed and test whether the evidence supports a broad move. Choose the comparison and presentation order that answer the user's question.

### Applicability and Scope

For “Which sectors stand out today?” start with the latest board. For “Is the AI rally broad?” identify the category and inspect its coins. Clarify ambiguous categories. Exclude DEX pools and chain-specific signals.

### Research Subject

Each snapshot selects up to 100 unique categories by descending rolling 24-hour USD volume, breaking ties by ascending ID. The Data view filters the full feed before delivery, with no cap floor. Preserve volume positions and report shortfalls. Categories overlap, so never sum them into a market total.

### Input Parameters

Use a saved board. The default `--method all` keeps the entire pool. Optional `--limit` and `--min-cap` (USD) affect highlights after comparisons. Use `--previous ID` for an earlier board under the same selection rule. The caller chooses the interval. Default `--mode rolling` accepts any positive source interval. Use `--mode nonoverlap` for disjoint windows. Only a 24-hour separation gives adjacent windows. For a source interval Δ in seconds, estimated overlap is max(0, 86400 − Δ) and gap is max(0, Δ − 86400).

### Capability Limits

A cap change can reflect supply changes. A rolling volume difference cannot establish interval volume or net flows. A new category may reflect reclassification. One daily snapshot cannot establish a seven-day return.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.categories.markets` | Coins Categories List with Market Data | Volume Top 100 in result.categories | `{"view":"volume_top100"}` | One category ID per observation |
| `market.coins.markets` | Coins List with Market Data | Members in result.coins | category ID, vs_currency usd, order market_cap_desc, per_page 250, page from 1 | One coin ID per category |

Load resources with the `data:` prefix. Call `query_data` with `method="rest"`, dataset ID, params and `presentation="saved"`. Use a fresh request UUID per billed query and reuse it on retries. Follow `read_result` for previews. Keep the latest distinct receipt for reuse. Fetch members only for relevant in-pool categories. Read consecutive pages until a short page (including page one) or the user's limit. A full last page leaves pagination open. Reaching the end says nothing about field coverage.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Performance | categories[].market_cap_change_24h | 24-hour cap change, % |
| Native | Size and activity | market_cap and volume_24h | Current cap and rolling USD traded |
| Derived | Turnover | 100 × volume_24h / positive market_cap | Board ratio, % |
| Derived | Sample turnover | 100 × sum(total_volume) / sum(market_cap) | Same-time coins with both valid volume and positive cap, % |
| Derived | Growth | 100 × (current volume / positive prior volume − 1) | Change in rolling totals, % |
| Derived | Rotation | Prior performance rank − current rank | Positions gained |
| Derived | Breadth | 100 × advancing coins / valid price_change_percentage_24h count | Advancing share, including flat coins in the denominator |
| Derived | Concentration | 100 × largest positive coin market_cap_change_24h / gross positive changes | Share of sample gains using signed USD cap changes |

> **Note** Use UTC. The calculator checks IDs, freshness and matching observations. Missing values stay unknown. Zero volume is valid. Use each metric's own sample size. For contributions use signed USD changes on positive-cap coins.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:market-sector-discovery/scripts/screen.py` | Rank the board, compare snapshots or inspect one category |

> **Note** Call `run_python` with this `script_path`, board `result_id` and `presentation="saved"`. For example, pass `["--method","rotation","--previous","<ID>"]`. For members, pass `--method members` and repeat `--members ID` in page order.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| performance | Which sectors gained most? | Rank cap change descending | A negative leader declined least |
| volume | Where is trading concentrated? | Rank rolling USD volume | Compare scale with direction |
| turnover | Which ratios merit a closer look? | Start with screens.turnover.raw and compare paired sample turnover when available | High turnover alone proves neither error nor opportunity |
| growth | Where did activity accelerate? | Compare both rolling totals and their change | Report overlap or gap using actual update times |
| rotation | Who moved up or down? | Rank common valid IDs at both updates with competition ties | A sector can rise in rank while losing value |
| emerging | Who just joined the leaders? | Cross into the top half rounded down with positive performance and volume growth | Separate this from entry into the volume Top 100 |
| members | Is the move broad? | Compare breadth, median return and sample net cap change with and without the largest gainer | Distinguish sample concentration from sector attribution |

Since 2026-02-04 the provider excludes rehypothecated assets such as wrapped, bridged and liquid-staked tokens from category cap. Member lists may include them. Rank alone cannot establish inclusion, and volume may follow different rules.

Use the board ratio for discovery. For a closer look, compare `members.sample_turnover` with the board and give the paired count. The calculator prefers the board timestamp or the largest fresh group sharing an update. Even with unknown provider coverage you can describe that sample.

Reserve `screens.turnover.top` for ratios reconciled at the board time with confirmed scope and complete paired data. A `raw_only` result still answers a screening question. Check `members.quality` for source offsets, missing fields and separate cap and volume scope when these affect interpretation. Matching totals alone do not prove coverage. If the aggregates disagree, explain what the sample shows and leave the discrepancy open. Never treat a price return as a cap change.

## 4. Result Delivery

**Result.** Answer in the user's language. Lead with the sector, measure, time and reason it stands out. Include denominators for sample claims and only the limitations that affect the answer. Keep all selected rows available.

**Rationale.** Cite source IDs, UTC updates, relevant ranks and prior values. Compare only shared IDs with advancing updates. List entries and exits separately without assigning prior ranks. Distinguish missing history, unchanged sources, no matches and failed requests. When comparisons are unavailable, still report usable current observations.

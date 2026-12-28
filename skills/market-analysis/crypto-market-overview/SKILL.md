---
name: crypto-market-overview
description: Assess the global crypto market overview, capitalization trend, drawdown,
  trading volume, turnover, Bitcoin dominance and Fear and Greed sentiment.
metadata:
  id: skill:crypto-market-overview
  version: 2.1.0
  category: Market Analysis
---

# Crypto Market Overview

## 1. Definition

### Core Capability and Objective

Determine whether the market has regained its previous high and whether trading activity supports the move. Separate size, path, participation and sentiment.

### Applicability and Scope

For “Has the market recovered this month?” compare the latest level with both the opening level and the highest observed level. For a current reading alone, use the global snapshot.

### Research Subject

A global USD snapshot, a market capitalization and volume history, or a Fear and Greed history. Each history has its own latest observation.

### Input Parameters

Use one receipt per selected source. By default use each available span. Repeat `--days N` for exact trailing windows of 1 to 36,500 days within the retrieved history. Select enough history to include both endpoints. The first window is primary.

### Capability Limits

Capitalization changes reflect price and supply. They cannot measure net capital flows. Global shares cannot establish how many assets advanced. Use breadth evidence for participation. A sampled drawdown can miss an intraperiod low.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.global.market` | Crypto Global Market Data | result.market for current totals, shares and sentiment | Current snapshot | One global update |
| `market.global.market_cap_chart` | Global Market Cap Chart Data | result.market_caps and result.volumes | USD history covering the comparison | One point per series and timestamp |
| `market.global.fear_and_greed` | Global Fear & Greed Chart Data | result.observations for relative sentiment | Sentiment history | One index reading |

Select the chart for a path question and the index history for a percentile. Compare source timestamps before describing divergence. The latest global update can differ from either chart endpoint.

Find the required datasets with `search_datasets` and inspect their `data:` contracts with `load_resource`. Reuse saved results with matching scope and cutoff. For authorized reads only, use `query_data` with REST and saved presentation. Inspect complete documents with `read_result` when previews omit rows. Identify unavailable sources and separate test data from observations.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Size and activity | total_market_cap.usd, total_volume.usd, updated_at | USD market size and trailing 24h volume, Unix seconds |
| Derived | Implied valuation change | total_market_cap.usd × c / (100 + c), with c = market_cap_change_percentage_24h_usd above −100 | USD change in valuation only |
| Derived | Turnover | T = 100 × total_volume.usd / total_market_cap.usd | Percent of current capitalization traded |
| Derived | Implied prior turnover | T × (100 + market_cap_change_percentage_24h_usd) / (100 + volume_change_percentage_24h_usd) | Subtract from T for the change in percentage points |
| Derived | Share outside BTC and ETH | 100 − market_cap_percentage.btc − market_cap_percentage.eth | Percent including stablecoins |
| Derived | Endpoint change and drawdown | 100 × (market_cap / reference − 1), using the initial value for change and the running high for drawdown | Percent, most negative drawdown and latest distance from peak |
| Derived | Volume comparison | 100 × (latest volume_24h / median of earlier non-overlapping volume_24h − 1) | Percent above or below prior activity |
| Derived | Sentiment rank | 100 × count(value ≤ latest value) / valid observations | Inclusive percentile within the selected observations |

> **Note** Join chart series by timestamp_ms. For drawdown require exact endpoints and no gaps over one hour on a one-day chart or one day on longer charts. Endpoint growth can survive an interior gap. Use prior volume readings at least 24 hours apart, including distance from the latest. Never add overlapping rolling volumes or interpret a change between rolling levels as incremental trading. Report null for an unavailable baseline.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:crypto-market-overview/scripts/analyze.py` | Compute level, turnover, path, peak and trough dates, volume baseline and index rank over one or more horizons. |

> **Note** Pass this ID as `script_path` to `run_python` with the primary saved `result_id`. Supply analysis options in `args`, repeating `--add ID` for each additional current receipt. Preserve the evidence IDs for replay.

## 3. Analysis Methods

Choose the comparisons that resolve the question. Check the length of the history before interpreting its shape.

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Recovery test | Did a rebound repair the loss? | Compare opening, peak, trough and latest market cap on the same dates | A path of 100, 150, 120 is up 20% from the start and still 20% below its high. An incomplete path leaves the worst loss open. |
| Activity confirmation | Did trading keep up with the move? | Compare turnover with its implied prior level and latest volume with its prior median | Rising volume with falling turnover means size grew faster. Large turnover during a decline can reflect selling. |
| Concentration check | What does BTC dominance imply? | Report BTC, ETH and residual shares alongside the market direction | A high share describes composition. Claim a shift only with an earlier comparable share. |
| Sentiment divergence | Is the mood unusually strong for this window? | Compare the index change in points and inclusive rank with the same-ended cap trend | If history endpoints differ, date each reading separately. A high rank in a short sample has limited historical meaning. |

## 4. Result Delivery

**Result.** Lead with the dated market direction and recovery gap, or the requested activity or sentiment comparison. Give each window its own coverage.

**Rationale.** Cite the source updates, measured levels and comparison base. Distinguish an implied prior ratio from a recorded observation. Explain when stale or missing readings could change the conclusion.

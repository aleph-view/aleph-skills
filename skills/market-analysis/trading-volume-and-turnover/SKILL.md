---
name: trading-volume-and-turnover
description: Assess trading activity for a major coin or altcoin using rolling 24-hour
  USD volume, circulating market cap and comparable daily history. Explain why its
  turnover-to-cap ratio changed.
metadata:
  id: skill:trading-volume-and-turnover
  version: 1.2.1
  category: Market Analysis
---

# Trading Volume and Turnover

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Determine whether more dollars traded and whether trading was unusually large relative to the coin’s own circulating market capitalization.

### Applicability and Scope

Use for “Was trading busier than yesterday?” or “Why did the turnover ratio rise while dollar volume fell?” A current reading, a one-day change and a historical rank each require different amounts of history.

### Research Subject

One verified asset ID. Each USD volume reading covers a rolling 24 hours across venues. Join cap to volume by coin and exact observation timestamp.

### Input Parameters

Supply the coin ID. Use the user’s UTC cutoff or the last completed UTC hour. Default to seven prior daily observations for a baseline, selectable from 1 to 90. A shorter requested window can still require an earlier chart to compare with the preceding day.

### Capability Limits

Coin-wide traded value cannot identify buyer direction, unique traders or the venue that supplied the increase. Overlapping 24-hour snapshots cannot be added to calculate intraday or weekly turnover.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Returns historical circulating cap and rolling 24-hour volume alongside prices. | `id` — coin ID, `vs_currency` — quote currency, `from` and `to` — UTC range bounds in Unix seconds | One coin and timestamp within each metric series |

Load `load_resource(id="data:market.coin_charts.market_chart_range")`. Reuse a suitable target USD chart, otherwise call `query_data(method="rest", dataset_id="data:market.coin_charts.market_chart_range", params={"id":<coin ID>,"vs_currency":"usd","from":<start>,"to":<cutoff>}, presentation="saved")`. Start at least the number of requested baseline days plus one sample interval before the cutoff. Read `result.volumes` and `result.market_caps`.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Rolling traded value and circulating cap | `volumes[].volume_24h` (V) and `market_caps[].market_cap` (C) at their respective `timestamp_ms` | USD traded over the preceding 24h and USD circulating valuation |
| Derived | Turnover to cap | `R[t] = 100 × V[t]/C[t]` | Percent of circulating market cap traded over 24h |
| Derived | Day-over-day changes | `V[now] − V[prior]`, `100 × (V[now]/V[prior] − 1)`, `100 × (C[now]/C[prior] − 1)`, `R[now] − R[prior]` | USD, volume and cap percent changes, ratio change in percentage points |
| Derived | Historical reference | Median of valid prior R values. Empirical percentile = `100 × count(prior R ≤ current R) / count(valid prior R)`. | Percent and percentile within this coin’s observed daily sample |

> **Note** Anchor at the latest cap or volume timestamp at or before cutoff. The script accepts a lag of at most one median cadence, floored at five minutes and capped at one day. For each previous day take the observation at or up to five minutes before the same clock time. A missing leg stays missing. Zero current volume is valid, zero cap prevents a ratio, and zero prior volume still permits a dollar change. The median and percentile require at least three valid prior ratios. This minimum is a coverage rule.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:trading-volume-and-turnover/scripts/activity.py` | Match daily readings and calculate changes in dollars and cap, volume-to-cap ratios, baseline median and empirical percentile. |

> **Note** Call `run_python(script_path="script:trading-volume-and-turnover/scripts/activity.py", result_id=<saved USD chart result_id>, args=["--coin",<ID>,"--end",<Unix seconds>,"--days","7"], presentation="saved")` using string arguments. Decode the saved calculation’s `result.stdout`.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Compare dollar activity | Did more trade than yesterday? | Compare the current and previous day’s rolling USD readings at the actual anchors. Give both amounts and the absolute difference. | A higher amount supports more traded value. A few hours of snapshots leave the full-day change unresolved. |
| Explain a ratio move | Why did turnover relative to cap rise? | Compare V, C and R at both times. Check whether a smaller denominator outweighs lower dollar volume. | A higher R with falling V and faster-falling C supports a denominator-driven rise. This does not identify the number of trades. |
| Put today in context | Is this reading unusual for this coin? | Compare R to the prior median and empirical rank on distinct daily anchors. Give eligible and requested day counts. | A high rank in a short or sparse history has limited resolution. With fewer than three valid days, give available dated observations. |

## 4. Result Delivery

**Result.** Lead with whether activity in dollars increased and, when asked, why the turnover ratio moved or where it ranks in the baseline. Identify the coin and both observation times.

**Rationale.** Give the dollar volumes, circulating caps and ratio readings behind the answer. For a baseline give the median, rank and valid day count. Cite the chart and calculation receipts. State any lag from the price-study endpoint when discussing the two together.

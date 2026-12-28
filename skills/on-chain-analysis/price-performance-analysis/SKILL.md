---
name: price-performance-analysis
description: Analyze a token's USD price and its DEX pool's trading volume (USD turnover)
  from OHLCV. Trace price moves, compare turnover across periods, locate volume spikes
  and measure how long they lasted.
metadata:
  id: skill:price-performance-analysis
  version: 3.3.1
  category: On-chain Analysis
---

# DEX Pool Price and Volume Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Use closed candles to answer a price question, a trading volume question, or both. Price is USD per target token. Volume is the total USD traded in the pool during each candle, counted once per trade. Use the same saved candles when the price and turnover windows overlap.

### Applicability and Scope

Use for returns, volatility, drawdowns and breakouts, and to check how much trading accompanied a rally or selloff. For a turnover-only question, compare equally long periods, identify the bars that added or lost the most dollars, and measure how long activity stayed elevated. This comparison also applies when price is flat.

### Research Subject

One token in a single network and pool, priced in USD per unit. Identify it by its full contract address. Each candle is keyed by its UTC opening and interval. Keep the token and interval fixed across the price path.

### Input Parameters

Use the network, full pool and token addresses, and the token's verified pool side. Use completed candles in a UTC window with inclusive `start` and exclusive `end`. Supported intervals are 1/5/15 minutes, 1/4/12 hours and 1 day. With no dates, use the available part of the last seven days through the latest completed boundary in the receipt. Set explicit dates for a historical comparison. Gather earlier candles when the question needs a preceding benchmark. For turnover alone, default to hourly bars and use the immediately preceding equal-duration period as the reference. An explicit reference must be earlier, equally long and non-overlapping. The turnover calculator also accepts 1/15/30-second bars where available.

### Capability Limits

Pool prices measure historical movement. Intrabar extrema establish a traded range but cannot order trades within the bar. Close-sampled drawdown depends on bar size. A causal explanation needs timed events, trades or participant evidence. Executable P&L needs actual fills and costs. Token quantities require units traded. A question about buy-side or sell-side dollars goes to `skill:buy-sell-pressure-analysis` for directional trades.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:charts:pool_ohlcv` | Pool OHLCV Chart by Pool Address | OHLCV candles for the selected token and metadata for both tokens | `network` L4 network ID, `pool_address` full pool address, `timeframe` candle unit | One pool candle per selected interval, keyed by opening timestamp |

Load `load_resource(id="data:onchain:charts:pool_ohlcv")`, then call `query_data(method="rest", dataset_id="data:onchain:charts:pool_ohlcv", params=…, presentation="saved")`. Read `result.candles`. Use a UUID `request_id` when required for billing.

> **Note**
> - **Interval.** Honor an explicitly requested interval. Otherwise choose `timeframe` and `aggregate` (a string, default `"1"`) using the pool's age and the period under study. Use `minute` for a newly opened pool or a short move, `hour` for intraday swings, or `day` for a multiweek trend when the pool has enough history. Use the same interval for retrieval and calculation.
> - **Page size and currency.** Set `limit=100` and `currency="usd"` on every request. For a UTC window ending at an exclusive boundary, start with `before_timestamp=end_epoch_seconds−1`. For earlier pages use the oldest returned opening minus one second. Continue back to the earliest required benchmark or study opening. Stop on exhaustion, a repeated page or an error and report actual coverage.
> - **Token.** `token` selects which coin's candles to return. Prefer its full contract address. The API accepts the actual address of either pool token or the literal `base` or `quote` from the pool metadata. Switching tokens can reverse the order of the two coins in the chart response. When supplied, the chart's priced token (`result.context[0].base.address`) must match the target address. If that address is missing, the full token address in the request can establish identity. A symbolic side alone cannot.
> - **Empty intervals.** Use `include_empty_intervals=false` (the default). A confirmed interval with no swaps has zero trading volume and no observed price for that interval. With `true` the API returns a candle with zero volume and all four prices set to the preceding close. A gap caused by incomplete coverage or a failed page has unknown volume. Use observed candles for price methods. The standalone turnover comparison also accepts padded candles when all pages and the declared scope use the same empty-interval policy.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Time and price | `candles[].timestamp`, `open`, `high`, `low`, `close` | UTC opening time and USD per target token. Close time is opening time plus the candle interval. |
| Native | Pool turnover | `candles[].volume` | Traded value in USD for the pool candle. Zero is a valid observation. |
| Derived | Period performance | Final close minus first open for the dollar change. Return = 100 × (final close / first open − 1). Take the maximum high and minimum low over the window. | USD per token, percent and traded range. Apply the same return formula to holding periods ending together. |
| Derived | Price variability | Sample standard deviation of consecutive close-to-close log returns × 100 | Percent per candle, unannualized. Compare equally long windows at the same sampling interval with at least two returns each. |
| Derived | Persistence and concentration | Starting at the first open, count rising, flat and falling steps to successive closes. Rank continuous advances and declines by their return. Divide the largest N positive dollar changes by total positive dollar changes. | Count, duration, percent return and share of gross upward movement. |
| Derived | Drawdown and recovery | At each close measure 100 × (close / highest close so far − 1). Date the deepest decline. Find the first later close reaching that peak. While underwater, loss retraced = 100 × (last close − trough) / (peak − trough). | Percent, peak and trough prices, UTC times and elapsed time. |
| Derived | Prior trading range and follow-through | Highest high and lowest low of N completed candles strictly before the event. Compare the event high, low and close and subsequent closes with those fixed levels. | USD levels, direction, consecutive closes beyond the level and first close back inside or at the level. |
| Derived | Relative turnover | Sum the event candles' volume. Divide by the median total volume of N immediately preceding, non-overlapping windows of the same duration. | Multiple of typical prior turnover, paired with the signed price change over the event. |
| Derived | Window turnover and change | Sum the USD volume of all closed bars in each window. Change = target total − reference total. Divide the change by a positive reference total for percentage growth. | USD and %. With missing volume, give the observed subtotal and usable/expected bars for that window. |
| Derived | Contribution by interval | Pair bars by their position in each window. Subtract reference volume from target volume. Divide a positive increment by the sum of all positive increments. | USD and share of gross increases. Rank declines separately and show their offset in dollars. |
| Derived | Elevated turnover duration | Use the reference window's median bar volume times the chosen multiple (default 1). Count consecutive target bars strictly above it. | UTC start/end and duration. Equality ends a run. Missing bars split observed runs and leave the full duration uncertain. |
| Derived | Named peer growth gap | Subtract a specified same-chain peer market's percentage growth from the subject's growth over matching windows. | Percentage points when both growth rates are defined. |

> **Note** Use unrounded observations. Two boundary prices suffice for a period return. Range, volatility, path or volume comparisons require the corresponding fields and scheduled intervals. A missing observation leaves the affected measure unavailable. A zero denominator leaves its ratio undefined.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:price-performance-analysis/scripts/interval_comparison.py` | Calculate endpoint change, traded range, volatility and matched-cutoff returns. Add `--previous` for the immediately preceding equal-duration window. |
| `script:price-performance-analysis/scripts/price_path.py` | Calculate dated legs, concentration, close-sampled drawdown and recovery. Add `--event-at` (the candle opening) to test a breakout against the prior range. |
| `script:price-performance-analysis/scripts/price_volume.py` | Calculate the selected event window's signed return and turnover against the median of comparable prior windows. |
| `script:price-performance-analysis/scripts/pool_volume.py` | Compare two turnover windows, rank gains and offsets, measure time above the reference and optionally compare a named peer. |

> **Note** Use `run_python(script_path=<Script ID>, result_id=<primary snapshot ID>, args=[…])`. For the three price methods, pass `--network`, `--pool`, `--token` (full address), `--side` (pool side), `--timeframe`, `--aggregate` and the selected UTC `--start` and `--end`. Add each saved continuation with `--page <result_id>`. Use `--verified-capture-time` when the receipt's `saved_at` is its original live capture. The scripts read saved data. Fetch any required benchmark history before running them.

For `pool_volume.py`, pass `--scope` followed by a JSON object with `network`, `pool`, `token` (full address), `side` and `target` (two aligned UTC strings). Optional scope fields are `reference` (two UTC strings), `timeframe`, integer `aggregate`, and `include_empty_intervals`. Use `--page` for each continuation, `--top-k` for ranking depth and `--baseline-multiple` for the persistence threshold. A named peer takes `--peer <result_id>` and `--peer-market` with its pool, token and side. Use `--verified-capture-time` only for a verified original capture.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Interval comparison | How far did price move? Was this period more volatile than the previous one? | Pair endpoint return with traded range. For a change of pace, compare equal-length adjacent windows at the same grain. For a holding-period question, compare returns ending at a common cutoff. | A small net change can coexist with large hourly fluctuations. State which period gained more or fluctuated more, and give both readings. |
| Price path analysis | Was the move sustained, how deep was the decline, or did a breakout hold? | Put closes in time order. Combine dated legs and the largest intervals' share of gains with peak, trough and recovery. For a breakout, fix a reference range using only candles before the event. | Distinguish a steady rise from a single jump, partial rebound from full recovery, and an intrabar crossing from later closes that stayed beyond the level. |
| Joint price and volume analysis | Did unusually heavy trading accompany a rally or selloff? | Use the event specified by the user or select a dated move from the price path. Pair its signed return with total turnover, the prior median and their ratio. | State the direction, size of the price move and turnover multiple together. OHLCV measures pool activity. Identifying buyers or sellers requires trade-level evidence. |
| Turnover comparison and persistence | Did more dollars trade, which hours explain the change, and how long did high activity last? | Compare totals across two equal windows. Pair their bars by position to rank increases and offsetting declines. Track contiguous target bars above the reference bar median times the stated multiple. | Give both totals, net change, leading intervals and observed duration as requested. The busiest bar can differ from the bar contributing the most new turnover. A named peer can supply a same-window growth comparison. |

For an interval comparison, `--horizons` selects holding periods (defaults: 1h, 6h, 24h, 7d). For a price path, `--top-n` selects how many upward intervals to combine (default 1), `--rolling-bars` sets the persistence window (default 3), and `--peak-at` selects a dated reference close for recovery. For a breakout, `--lookback-bars` counts prior candles (default 6). For joint price and volume analysis, `--baseline-windows` counts prior event-length windows (default 6). State the chosen baseline and available follow-up. A final-bar breakout can establish where the bar closed, with follow-through still unobserved.

## 4. Result Delivery

**Result.** Name the pool, target token, USD basis, UTC period and candle interval. Answer the user's question with the relevant method or combination. For Research, organize the handoff into `analysis_scope`, `measurements`, `findings`, `evidence`, `coverage_and_limitations` and `investigation_leads`.

**Rationale.** Give the dated prices or traded values, comparison window, number of observations and source receipts supporting the conclusion. Identify which comparisons remain open when coverage is incomplete.

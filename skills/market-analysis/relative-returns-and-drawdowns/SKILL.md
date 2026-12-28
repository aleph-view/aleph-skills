---
name: relative-returns-and-drawdowns
description: Compare the USD return of a major coin or altcoin with BTC, a peer, its
  peg or its underlying. Identify the strongest relative intervals, sampled drawdown
  and recovery.
metadata:
  id: skill:relative-returns-and-drawdowns
  version: 1.2.1
  category: Market Analysis
---

# Relative Returns and Drawdowns

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Measure how far a coin moved, when it diverged from its benchmark, and whether a buyer at the observed drawdown peak recovered by the cutoff.

### Applicability and Scope

Use for “Did ETH beat BTC this week?”, “When did it lag most?” or “How far did the stablecoin trade from its target?” Coin-wide USD history supports comparisons across coins.

### Research Subject

One verified coin ID per series. Compare the same quote currency and UTC window. Use each valid positive finite price once per timestamp.

### Input Parameters

Supply the target coin ID. Use the requested dates, otherwise seven days ending at the last completed UTC hour, with a trailing 24-hour view for longer windows. Honor a specified comparator. Default to BTC for an ordinary coin and ETH for BTC. For a verified constant USD peg use its target, for a wrapped asset or non-USD peg use the underlying’s USD history. For a peer group state the selection basis and exclude the subject.

### Capability Limits

Sampled prices can miss intraperiod highs and lows. A missing endpoint can prevent a full-window return while permitting an interior drawdown or an aligned relative interval. A relative move alone supplies timing evidence for subsequent investigation.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Returns separate time series for prices, market caps and rolling volumes. | `id` — coin ID, `vs_currency` — quote currency, `from` and `to` — UTC range bounds in Unix seconds | One timestamp and value in each series for one coin |

Load `load_resource(id="data:market.coin_charts.market_chart_range")`. For each distinct coin call `query_data(method="rest", dataset_id="data:market.coin_charts.market_chart_range", params={"id":<coin ID>,"vs_currency":"usd","from":<start>,"to":<end>}, presentation="saved")`. Use automatic granularity. When possible allow an extra sample interval at the boundaries for cadence estimation. Filter observations to the study period. Read `result.prices`. Reuse the target receipt for a trading-activity question when its history is long enough.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Sampled USD price | `prices[].timestamp_ms`, `prices[].price` | UTC epoch milliseconds and USD per coin |
| Derived | Period return | `100 × (P1/P0 − 1)` | Percent between qualifying endpoints |
| Derived | Relative performance | `100 × (P1/P0 − B1/B0)` and `100 × ((P1/P0)/(B1/B0) − 1)` | Excess return in percentage points and return on the coin/benchmark ratio in percent |
| Derived | Worst sampled drawdown and recovery | Minimum over t of `100 × (P[t]/max(P[0:t]) − 1)`, with the running maximum inclusive of t. First later price at or above that peak gives recovery. | Peak-to-trough percent, peak and trough times, first recovery time if observed |
| Derived | Strongest relative interval | Compute excess return for each pair of successive observations matched on both charts. Select the largest positive or most negative difference and count eligible intervals. | Percentage points and UTC interval |
| Derived | Peg deviation | `100 × (P[t]/verified_target_usd − 1)` | Signed percent at the close and at the largest absolute sampled deviation |

> **Note** P and B are `prices[].price` on the target and benchmark. For a period return both target endpoints must be within the smallest of median cadence, one day and one tenth of the requested window. Benchmark tolerance is the smaller of five minutes and half each series’ median cadence. Skip successive intervals if either series has a gap over 1.5 times its cadence capped at one day. These are alignment rules. They do not establish whether a return is economically material.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:relative-returns-and-drawdowns/scripts/performance.py` | Compute returns, relative intervals, drawdown, recovery and optional constant-peg deviations from saved USD charts. |

> **Note** Call `run_python(script_path="script:relative-returns-and-drawdowns/scripts/performance.py", result_id=<target chart result_id>, args=["--coin",<ID>,"--start",<Unix seconds>,"--end",<Unix seconds>], presentation="saved")` using string arguments. Append `--benchmark <distinct coin ID> <chart result_id>` per comparator or `--peg-usd <verified positive target>` for a constant peg. Decode `result.stdout` in the saved calculation.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Hold-period comparison | Did the coin outperform over the requested dates? | Compare the two aligned endpoint returns and their gap. Use the pair return when the investor measures value in units of the benchmark. | Positive excess can accompany a USD loss. If a benchmark endpoint is missing, retain eligible single-coin findings. |
| Locate divergence | When was relative weakness greatest? | Rank signed excess over adjacent matched intervals. Show both component returns for the most negative interval. | The largest measured divergence is conditional on the sampling interval and coverage. A missing sample breaks adjacency. |
| Measure downside and recovery | What happened to a buyer at the peak? | Track each observation against its earlier running high and check subsequent observations for recovery. | A positive whole-period return can coexist with a deep drawdown. If still below the peak, give the last observed shortfall. |
| Assess peg or wrapper tracking | Did the asset trade below its target? | Compare with the verified USD peg or a synchronized underlying series. For a supplied tolerance, inspect consecutive dated samples outside that band. | Report the observed span and gaps. Daily samples cannot establish uninterrupted minute-by-minute deviation. |

## 4. Result Delivery

**Result.** State the coin, requested window, actual endpoints and requested comparison. For timing or recovery questions give the interval, peak, trough or first recovery time that answers the question.

**Rationale.** Show the raw prices or component returns, units, cadence, eligible interval count and any missing parts of the window. Cite the chart and calculation receipts. For a peg include the target and its basis.

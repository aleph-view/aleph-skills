---
name: market-regime-and-correlation-review
description: Measure changes in realized volatility and pairwise correlation in a
  fixed basket across adjacent equal UTC windows.
metadata:
  id: skill:market-regime-and-correlation-review
  version: 1.0.0
  category: Market Analysis
---

# Market Regime and Correlation Review

## 1. Definition

### Core Capability and Objective

Did volatility and pairwise correlation rise together in my frozen basket?

Measure changes in realized volatility and pairwise correlation in a fixed basket across adjacent equal UTC windows.

### Applicability and Scope

Did the typical daily volatility rise while the typical pair moved closer together? Rising volatility alone leaves co-movement unresolved.

### Research Subject

One daily USD series per frozen market coin ID. Use the same universe for both periods. Select at least two coins and three returns per window.

### Input Parameters

Supply `--ids ID,ID --start UNIX_SECONDS [--days 30]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

A short sample is descriptive. Correlation can rise without a portfolio loss and does not establish causality, persistence or future diversification.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Timestamped USD marks | id, vs_currency=usd, from, to, interval=daily | Coin and timestamp |

Request daily charts in ID order from UTC midnight through the boundary after twice the selected days. Specify Unix seconds for from and to. Require exactly aligned closing marks at each daily timestamp. A shared boundary mark supplies the first return in the later period.

Use daily marks throughout. A shorter hourly history under the 20 January 2027 access changes cannot complete this daily grid.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | prices[].timestamp_ms, price | Daily USD observations |
| Derived | Daily volatility | Median across assets of sample standard deviation of daily simple returns × 100 | Daily percent, no annualization |
| Derived | Typical correlation | Median Pearson correlation across distinct unordered pairs | Unitless. Omit constant pairs and withhold joint change when pair coverage differs |

> **Note** A stale series can suppress volatility and make correlation undefined. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:market-regime-and-correlation-review/scripts/analyze.py` | Measure changes in realized volatility and pairwise correlation in a fixed basket across adjacent equal UTC windows. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run market-regime-and-correlation-review analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Joint shift | Did both measures increase? | Compare both signed changes without arbitrary thresholds | Rising volatility alone leaves co-movement unresolved |
| Panel audit | Is the comparison stable? | Check all days, pair counts and constant-price names | A stale series can suppress volatility and make correlation undefined |

## 4. Result Delivery

**Result.** Give both periods, common return count, medians, pair counts and changes. Separate the observed joint movement from conclusions about risk regimes.

**Rationale.** Compare both signed changes without arbitrary thresholds. Check all days, pair counts and constant-price names. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

---
name: portfolio-benchmark-and-stress-replay
description: Replay a hypothetical fixed-weight starting basket against a benchmark.
  Attribute its worst peak-to-trough loss without assuming rebalancing.
metadata:
  id: skill:portfolio-benchmark-and-stress-replay
  version: 1.0.0
  category: Wallet Analytics
---

# Portfolio Benchmark and Stress Replay

## 1. Definition

### Core Capability and Objective

How much did my hypothetical portfolio draw down versus Bitcoin and which assets drove it?

Replay a hypothetical fixed-weight starting basket against a benchmark. Attribute its worst peak-to-trough loss without assuming rebalancing.

### Applicability and Scope

Which holdings explain the biggest decline, and did Bitcoin fall at the same time? Independent drawdowns can have different clocks.

### Research Subject

Positive initial coin fractions totaling exactly one and one benchmark ID. Hold initial units fixed through the selected stress period.

### Input Parameters

Supply `--start UNIX_SECONDS --days N --weight ID FRACTION [--weight ID FRACTION ...] [--benchmark bitcoin]`. Brackets denote optional arguments and defaults. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

This simulation excludes flows, taxes, execution costs and rebalancing. Current constituents can introduce survivor bias. Never describe it as actual wallet performance.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Timestamped USD marks | id, vs_currency=usd, from, to, interval=daily | Coin and timestamp |

Use UTC midnight for the start. Request daily USD marks with Unix second from and to covering both ends. Supply one chart per weight in order, then a benchmark chart only if the benchmark is absent. Check the actual interval. A missing day invalidates the path. Freeze the basket before examining performance.

Require daily data even when a plan still offers hourly history after 20 January 2027. A shorter hourly series cannot fill a missing daily benchmark.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | prices[].timestamp_ms, price | USD per unit on the common UTC daily grid |
| Derived | Basket level | Sum of initial weight × current price / starting price | Unit initial wealth |
| Derived | Drawdown | 100 × minimum of current level / running maximum − 1 | Percent. Retain the earliest tied trough |
| Derived | Contribution | 100 × change in each weighted leg over portfolio loss window / peak basket level | Percentage points summing to basket drawdown |

> **Note** A positive contributor offsets part of the loss. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:portfolio-benchmark-and-stress-replay/scripts/analyze.py` | Replay a hypothetical fixed-weight starting basket against a benchmark. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run portfolio-benchmark-and-stress-replay analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Stress comparison | Did the benchmark fare better? | Compare each path’s own worst decline and report both date pairs | Independent drawdowns can have different clocks |
| Attribution | Which asset contributed the most? | Reprice both basket legs and benchmark at the portfolio dates | A positive contributor offsets part of the loss |

## 4. Result Delivery

**Result.** Lead with the hypothetical loss, benchmark loss and difference in percentage points. Include the benchmark return over the portfolio loss window, contributions and any missing timestamps.

**Rationale.** Compare each path’s own worst decline and report both date pairs. Reprice both basket legs and benchmark at the portfolio dates. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

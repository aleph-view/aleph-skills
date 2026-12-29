---
name: cross-pool-price-dislocation
description: Measure persistent USD closing price gaps for the same Ethereum token
  across selected pools.
metadata:
  id: skill:cross-pool-price-dislocation
  version: 1.0.0
  category: On-chain Analysis
---

# Cross-Pool Price Dislocation

## 1. Definition

### Core Capability and Objective

How long did these pools disagree on the USD close for the same token?

Measure persistent USD closing price gaps for the same Ethereum token across selected pools.

### Applicability and Scope

How many consecutive hours did a cross-pool gap exceed my threshold? A single print can exaggerate the difference.

### Research Subject

At least two full 20-byte pool addresses and one common token contract. Freeze the set, direction, UTC hours and materiality band before examining results.

### Input Parameters

Supply `--token ADDRESS --pools ADDRESS,ADDRESS --start UNIX_SECONDS --end UNIX_SECONDS --band-bps B`. Set `--as-of` to the latest permitted receipt time with an explicit UTC offset. Confirm ambiguous identities, rules and clocks before retrieving data.

### Capability Limits

Hourly closes can occur at different trade times. They establish neither a simultaneous swap opportunity nor executable size. Unknown depth stays explicit.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:charts:pool_ohlcv` | Pool OHLCV Chart by Pool Address | Closed hourly USD candles | network=eth, pool_address, timeframe=hour, aggregate=1, token=target address | Pool and UTC hour |

Set token to the exact same target contract address for every pool. Request one USD chart per pool in order, with aggregate 1, empty intervals disabled and enough candles. Use before_timestamp=end minus one second for a historical end. Require full hours in [start, end), at most 1,000. Check both context members. For a saved base or quote selector, verify that the selected member is the target in every pool. A USD chart for the opposite member cannot be inverted to reconstruct the target.

Request candles by the supplied pool addresses. Pool list pagination changes on 20 January 2027 do not establish a change in candle availability. Verify each actual hour.

Use `search_datasets` and `load_resource` with the `data:` prefix. Inspect the exact input, version, access, coverage and price before using method `rest`.

Reuse authorized matching receipts. For an approved new read, use `query_data` with `presentation="saved"` and a new request UUID. Retain that UUID for identical transport retries. Follow `read_result` through the last saved page. Stop on denied access, missing coverage or unapproved cost. A new upstream page is a separate read.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observations | candles[].timestamp, close, volume and both context token addresses | UTC seconds, USD close and positive observed volume |
| Derived | Spread | 10,000 × (highest close − lowest close) / lowest close | Basis points across all requested pools |
| Derived | Longest run | Maximum consecutive common hours strictly above the selected band | Hours. A missing or empty bucket breaks a run |

> **Note** Separated breaches do not form a continuous run. Distinguish an observed zero from missing evidence. Preserve original units and round only for display.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:cross-pool-price-dislocation/scripts/analyze.py` | Measure persistent USD closing price gaps for the same Ethereum token across selected pools. |

> **Note** Use `run_python` with the script ID as `script_path` and the first saved document as `result_id`. Supply each additional ID as a separate `--add ID` pair in order, then `--as-of UTC` and the selection above as string arguments. For the CLI use `aleph skill run cross-pool-price-dislocation analyze.py FIRST_FILE` with the same flags and receipt files named by ID with a JSON extension in one directory. Read JSON stdout and check the exit code. Exit 2 withholds a conclusion.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Dislocation | How far apart were the pools? | Compare high and low prices on each common hour | A single print can exaggerate the difference |
| Persistence | Was it sustained? | Count adjacent qualifying hours and report gaps | Separated breaches do not form a continuous run |

## 4. Result Delivery

**Result.** Give the longest run, per-hour pool closes and reported trading volumes, dispersion, band and absent hours. State that capacity is unknown.

**Rationale.** Compare high and low prices on each common hour. Count adjacent qualifying hours and report gaps. Cite the selection, receipt IDs, retrieval and source times, calculation inputs and missing evidence. Report unresolved causes separately.

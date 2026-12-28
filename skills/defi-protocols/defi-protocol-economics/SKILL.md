---
name: defi-protocol-economics
description: Estimate gross swap fees for one Ethereum Uniswap V3 pool over three
  complete UTC days. Check the assumed fee tier against the observed pool, compare
  daily fee contributions and test a user-specified gross fee target.
metadata:
  id: skill:defi-protocol-economics
  version: 1.1.0
  category: DeFi Protocols
---

# DeFi Pool Fee Scenario

## 1. Definition

### Core Capability and Objective

How much gross swap fee volume would a specific pool's turnover imply at its observed fee tier? Which day contributed most, and would the three-day total meet a stated gross fee target?

### Applicability and Scope

Use for a constant-tier scenario on one Ethereum Uniswap V3 pool. The analysis uses 72 closed hourly USD turnover observations and an independently checked pool snapshot. Use price and volume analysis for a turnover comparison alone, execution cost analysis for a single swap, and liquidity analysis for depth or reserves.

### Research Subject

Identify the Ethereum pool by its full contract and match its exchange, base token and quote token across both receipts. Use the full base-token contract for the chart. Different pools for the same pair can charge different fees. Keep one record per hourly opening and count each pool's turnover once.

### Input Parameters

Require the pool contract and a fee percentage taken from its verified snapshot. Confirm any user-specified tier against that snapshot. Default to the latest three consecutive closed UTC dates at the requested cutoff. For a historical period specify the start and exclusive end at UTC midnight in Unix seconds, exactly three days apart. Ask for clarification if the pool or tier is ambiguous. Test a positive USD fee target only when the user supplies one for the whole period.

### Capability Limits

The tier is observed at retrieval. Applying it to all historical turnover is an explicit assumption. This calculation cannot establish actual fee collection, protocol revenue, incentives, liquidity provider returns, realized yield or profit. Keep those values unknown. Never extrapolate one pool to an entire protocol or a longer period.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:pools:info` | Pool by Address | Pool identity, fee percentage, exchange and token relationships | network=eth, address, include=base_token,quote_token,dex | One pool snapshot |
| `onchain:charts:pool_ohlcv` | Pool OHLCV Chart by Pool Address | Hourly USD trading volume and token orientation | network=eth, pool_address, timeframe=hour, aggregate=1, currency=usd, token, include_empty_intervals=false, before_timestamp, limit | One pool candle at its UTC opening |

Load each ID with the `data:` prefix. Check the current price and access, then reuse matching saved results. For a new authorized read, use `query_data` with `method="rest"` and `presentation="saved"`. Inspect the original parameters and full document with `read_result`. Keep both saved IDs and timestamps.

In `result.pools[0]`, verify the address, network-qualified resource ID, exchange and both token relationships. Cross-check the fee against the pool name when it includes a percentage. Set the chart's `token` to the full base contract. Check both token addresses in `result.context[0]`. For a fresh chart choose `before_timestamp` one second before the exclusive end and `limit=72`. A larger existing chart can cover the period. Keep the count of excluded hours. If a route fails or the selected pool lacks a tier, report the missing evidence. Never infer a fee from a token symbol.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Observed tier | result.pools[0].pool_fee_percentage | Percent of traded value at the snapshot |
| Native | Hourly turnover | result.candles[].volume keyed by timestamp | USD per closed hour |
| Derived | Daily gross fee scenario | Sum of 24 hourly USD volumes × tier / 100 | Conditional USD for one UTC date |
| Derived | Period fees and contribution | Sum of three complete daily estimates. Divide each daily amount by the positive total and multiply by 100 | USD and percent of the modeled period |
| Derived | Daily change | 100 × (current fee estimate − prior estimate) / prior estimate | Percent between adjacent complete days with a positive prior amount |
| Derived | Target turnover | 100 × requested gross fee USD / tier | USD turnover required to reach a stated fee target |

> **Note** The tier input is a percentage, so divide by 100 once. Use unrounded amounts throughout. A reported zero is valid. Missing or null hours leave the day's total unknown. Any incomplete day suppresses the period fee, contributions and target verdict. A zero denominator leaves a percentage undefined.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:defi-protocol-economics/scripts/analyze.py` | Match pool identity and tier, verify hourly coverage, then estimate daily and total gross fees and optional target coverage. |

> **Note** In `run_python` use the Script ID as `script_path` and the saved pool information ID as `result_id`. Pass `--candles CHART_ID --pool ADDRESS --fee-pct PERCENT --start START --end END` as separate option and value strings in `args`. Add `--target-fees-usd AMOUNT` only for an explicit target. For local replay place both original saved files together and run `aleph skill run defi-protocol-economics analyze.py POOL_FILE` with the same arguments. A nonzero exit indicates an input or consistency failure.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Three-day gross fee estimate | How large could gross swap fees be? | Confirm one tier, both contract identities and all 72 hourly volumes. Compare the period estimate with the sum of the three daily estimates | A tier conflict invalidates the scenario. Historical fee settlement requires independent swap records |
| Daily contributions | Which day mattered most? | Compare full-day amounts, each day's share and changes between adjacent complete dates. Preserve ties | With a fixed tier, changes follow turnover. Missing hours can conceal the leading day |
| Target test | Would this turnover cover a gross fee target? | Compare modeled fees with the target and actual turnover with required turnover. Report the signed USD surplus or shortfall | The calculation holds turnover and tier fixed. It cannot establish what any party retained |

## 4. Result Delivery

**Result.** Lead with the conditional three-day gross amount, assumed fee percentage, trading volume and count of valid hours. Identify the leading date and any requested target result. With incomplete coverage, present only supported daily figures and name the missing hours.

**Rationale.** Give the network, full pool and token addresses, UTC bounds, source IDs, observation times, daily numerators and period denominator. Explain the constant-tier assumption and keep recipients, revenue, costs and execution unverified.

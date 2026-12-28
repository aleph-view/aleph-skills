---
name: defi-yield-and-exit
description: Estimate the fee income a hypothetical equal-value WETH and USDC liquidity
  position would need at each hourly exit to match holding the same assets. Compare
  the largest hurdle with the final exit over three closed UTC days.
metadata:
  id: skill:defi-yield-and-exit
  version: 1.1.0
  category: DeFi Protocols
---

# LP Exit Fee Hurdle

## 1. Definition

### Core Capability and Objective

How much accumulated fee income would a liquidity provider (LP) need per dollar of starting capital to match holding the original basket? Find the highest and lowest hurdles across hourly closes and compare the final close with the peak.

### Applicability and Scope

Use a single Ethereum Uniswap V3 WETH/USDC pool as a price reference. Model one idealized full-range constant-product position, initially half WETH and half USDC by value. Assume USDC stays worth one dollar and the position adjusts without friction to each observed WETH price. Value fees separately at exit without reinvestment.

### Research Subject

Match the Ethereum pool contract, exchange, WETH base contract and USDC quote contract. Verify both token identifiers, decimals and the reported fee tier. The tier distinguishes pools with the same pair. It does not determine fees earned by a position.

### Input Parameters

Require the pool contract. Resolve ambiguous listings before calculation. Default to the three complete UTC dates preceding the earlier receipt's UTC date. A historical comparison may specify an earlier exclusive end at UTC midnight. Keep the initial opening price fixed across all 72 exits.

### Capability Limits

A bounded V3 position can hold different amounts or go out of range. This benchmark cannot establish historical V3 returns, actual fees, annualized yield, exit capacity, execution price, gas or slippage. A depeg changes both sides of the comparison. The hourly maximum excludes moves within an hour and cannot guide an earlier decision with hindsight.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:pools:info` | Pool by Address | Pool identity, creation time, fee tier, token metadata and exchange | network=eth, address, include=base_token,quote_token,dex | One pool snapshot |
| `onchain:charts:pool_ohlcv` | Pool OHLCV Chart by Pool Address | WETH opening and closing prices in USD and token orientation | network=eth, pool_address, timeframe=hour, aggregate=1, currency=usd, token, include_empty_intervals=false, before_timestamp, limit | One pool candle keyed by its hourly opening |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse compatible saved documents. Check cost and permission before any new `query_data` REST read with saved presentation and a fresh request ID. Follow `read_result` cursors to complete each document. Stop at denied access, unknown cost, an inconsistent identity or missing prices.

Check both original requests, pool relationships and included tokens against the candle context. Use the full WETH contract as `token`. Set `before_timestamp` to one second before the exclusive end and `limit` to 72. A larger receipt can cover the same dates. Exclude other hours and ignore the pool snapshot's current prices, reserves and turnover. Never fill a gap with a prior close.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Price reference | pools.address, pool_fee_percentage, relationships, included and context | Ethereum pool, tier in percent, WETH and USDC contracts |
| Native | Entry and exits | First candles.open and each candles.close | USD per WETH. Each exit is the candle timestamp plus 3,600 seconds |
| Derived | Price ratio | r = exit close / initial open | Positive multiplier using a single common entry |
| Derived | Holding value | H = (1 + r) / 2 | USD per initial dollar. Holding return is 100 × (H − 1) percent |
| Derived | LP value before fees | L = sqrt(r) | USD per initial dollar. LP return before fees is 100 × (L − 1) percent |
| Derived | Fee hurdle | F = H − L = (sqrt(r) − 1)^2 / 2 | Accumulated exit value needed per initial dollar. Multiply by 10,000 for basis points (bp) of initial capital |
| Derived | Loss relative to holding | 10,000 × F / H | Positive shortfall in bp of the basket's exit value |

> **Note** The Uniswap v2 guide *Understanding Returns* gives the constant-product relation. With base amount x, quote amount y and entry price P, initially x = 1 / (2P) and y = 1 / 2. Keeping x × y fixed while y / x follows the exit price gives L above. Section 2 of *Uniswap v3 Core* describes the finite ranges omitted here. Treat each exit as a separate scenario. Never add the hourly hurdles.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:defi-yield-and-exit/scripts/analyze.py` | Validate the price reference and 72 hourly closes, calculate both returns and the two shortfall measures, then compare tied extremes and the final exit. |

> **Note** Call `run_python` with the Script ID as `script_path`, the saved pool `result_id` and `--candles CHART_ID --pool ADDRESS` as separate argument strings. Optionally add `--end UNIX_SECONDS` or `--hourly` for every exit. Use saved presentation and follow each `read_result` cursor in order until complete before parsing `result.stdout`. For local replay keep the original filenames together and run `aleph skill run defi-yield-and-exit analyze.py POOL_FILE` with the same arguments.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Match holding | How much fee income would offset divergence at a given exit? | Compare the initial basket and the LP at that close. Check L + F = H | Both can gain while the LP still trails. At the entry price the hurdle is zero |
| Exit comparison | Which hourly close required the most fees? | Rank unrounded F, preserve every tied time and compare the last exit with the highest hurdle | A return toward the entry price can reduce the gap. Leave the final share of the maximum undefined when all hurdles are zero |
| Denominator check | How large is the shortfall relative to holding? | Divide F by H and compare with F per starting dollar | A smaller remaining basket can amplify relative loss. Label each denominator explicitly |

## 4. Result Delivery

**Result.** Give the largest hurdle, every tied exit and the final hurdle in bp of starting capital. Show the two returns and loss relative to holding. For an hourly request give each exit time, price and fee value per initial dollar. State the full-range and fixed-dollar assumptions.

**Rationale.** Retain contract addresses, tier, source and calculation references, UTC boundaries, entry price, row indexes, excluded hours and any differences between adjacent closes and opens. Require a complete, unique hourly grid before ranking. Explain why the calculation cannot establish realized income or withdrawal feasibility.

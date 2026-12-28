---
name: perpetual-whale-activity-discovery
description: Check whether individual fills in an anonymous perpetual trade sample
  exceeded a chosen number of seconds of earlier average turnover. Report uncertain
  counts when size bands overlap the threshold.
metadata:
  id: skill:perpetual-whale-activity-discovery
  version: 1.1.0
  category: Market Analysis
---

# Perpetual Fill Size Screening

## 1. Definition

### Core Capability and Objective

Did any single observed fill exceed one second of average turnover for this perpetual contract? Estimate how large the biggest observed fill was relative to that benchmark. Use the same evidence to check a different threshold on request.

### Applicability and Scope

Use for a supplied sample of recent public executions and an earlier snapshot of the same market. Compare each occupied size band with a scale derived from the contract's rolling 24-hour turnover. A large fill can be one part of a larger order.

### Research Subject

One venue and one unexpired perpetual with a native base asset code and an unprefixed base-USD symbol. Match the full contract, coin ID and reported target asset. Verify that execution sizes are in units of this base asset. Exclude inverse, scaled, spot, ambiguous and builder-prefixed instruments.

### Input Parameters

Specify the contract, evidence cutoff with time zone, observed sample and positive size band width in base units. The default comparison is strictly greater than one average second. This gives a reproducible scale for a single execution. Set a different positive number of seconds when requested. By default require the ticker's last trade within five minutes of its receipt and the last sampled fill within one day after that receipt. Report any overrides.

### Capability Limits

The sample covers only the returned executions. The elapsed time between the first and last is no guarantee of consecutive fills or complete coverage. Results cannot identify whales, traders, parent orders, opening trades, liquidations, actual dollar proceeds or an hourly maximum. If the question requires those facts, explain what remains unavailable.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.derivatives.exchange_details` | Derivatives Exchange Data by ID | Earlier rolling turnover, converted last price and exact contract identity | id, include_tickers | One exchange snapshot and one row per ticker |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse an earlier saved receipt first. For a prospective screen check cost and permission before a `query_data` REST read with the venue ID, `include_tickers` set to `unexpired`, a fresh request UUID and saved presentation. Inspect the original request and complete document using `read_result`. A later receipt cannot supply an earlier benchmark. Stop on denied access, unknown cost or a missing or duplicated contract.

Separately require an authorized anonymous sample from that market. Check the native market, execution time in milliseconds, positive size and price, and unique trade key locally. Keep distinct executions at the same time separate. Reject a repeated key or a filtered, aggregated or mixed-market page. Verify the size convention against the contract terms. Never send raw rows, participant data or execution keys to the script. Without compatible observations leave the screen open.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Market key | params.id, exchanges.name, tickers.symbol, base, coin_id, target, target_coin_id, contract_type, expired_at | Require the same venue and unexpired perpetual |
| Native | Prior observations | tickers.converted_volume.usd, converted_last.usd, last_traded | Rolling USD turnover, USD per base unit and Unix trade seconds |
| Derived | Average second | Converted USD turnover divided by converted last USD price and 86,400 | Base units at the earlier price. Cross-check with the corresponding BTC conversions within one basis point to catch inconsistent units |
| Derived | Size bands | For positive size q and width w, count executions by integer k = floor(q / w) | The band includes k × w and excludes (k + 1) × w |
| Derived | Threshold | Average second multiplied by selected seconds | Count a whole band above only if its lower edge exceeds the threshold. An upper edge at or below the threshold rules out an exceedance. Otherwise the count is uncertain |
| Derived | Largest observed size | Divide the highest occupied band's edges by the average second | Range in average seconds of turnover |

> **Note** Keep source decimals through classification. The benchmark expresses turnover at a fixed earlier price. It does not measure native traded quantity or activity during a particular second. Never equate a stablecoin quote with a realized USD price. Missing or nonpositive conversion inputs invalidate the comparison.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:perpetual-whale-activity-discovery/scripts/review.py` | Validate the earlier ticker and anonymous summary, calculate turnover equivalents and classify the size bands. |

> **Note** Call `run_python` with this `script_path`, the earlier saved exchange `result_id` and `--sample JSON --as-of UTC_TIMESTAMP` as separate strings. Optional flags are `--seconds N --max-age SECONDS --max-gap SECONDS`. Read `result.stdout` as JSON. For local replay use `aleph skill run perpetual-whale-activity-discovery review.py SNAPSHOT_FILE` with the same arguments.

Pass one JSON object. Set `exchange`, `name`, `symbol`, `base`, `coin`, `target` and `target_coin` to the exchange ID, exchange name, ticker, base, coin ID, target and target coin ID. Set `kind` to `perpetual` and both `native` and `unit` to the verified base code. Give the sample receipt time as zoned ISO `received`, the microseconds from the final execution to receipt as `lag_us` and the first-to-last milliseconds as `span_ms`. Supply integer `returned` and `distinct` counts, a decimal string `step` for the band width and `bins` as increasing pairs of integer band index and positive count. Include every occupied band once.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Single-fill screen | Did any observed trade exceed the specified scale? | Compare occupied bands with the earlier contract average and report the largest interval | One confirmed fill establishes an exceedance. With only uncertain candidates, leave the answer open |
| Threshold sensitivity | Would a different size rule change the conclusion? | Keep the same market, sample, bands and benchmark. Change only the seconds multiplier | A changed count reflects the chosen rule. Refine ambiguous bands locally with permission or retain the uncertainty |

## 4. Result Delivery

**Result.** State whether any observed fill cleared the threshold. Give the confirmed, uncertain and remaining counts, total observations, sample span, largest range, earlier benchmark and chosen multiplier. Limit every conclusion to the supplied records.

**Rationale.** Preserve the exchange, instrument, receipt and calculation references, row index, sample provenance, unit checks, cutoff, trade age, elapsed gap and band width. Disclose the earlier fixed price and any coverage limitation. Preserve the last comparable observation if a later check fails.

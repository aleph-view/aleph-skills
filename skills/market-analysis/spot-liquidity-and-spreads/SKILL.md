---
name: spot-liquidity-and-spreads
description: Rank spot venues and pairs for a major coin or altcoin by share of eligible
  USD turnover. Compare quoted spreads and two-sided 2% depth in a dated ticker sample.
metadata:
  id: skill:spot-liquidity-and-spreads
  version: 1.1.2
  category: Market Analysis
---

# Spot Liquidity and Spreads

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Identify where observed spot turnover was concentrated and which representative markets quoted deeper liquidity on each side.

### Applicability and Scope

Use for “Where did most ETH trade?” or “Did the highest-volume pair also have the tightest spread and deepest bids?” The sample can contain centralized venues and DEX markets in the spot ticker sample.

### Research Subject

One verified base-side coin across spot tickers. Identify a pair by exchange identifier, base, target and pool ID or address where available. Across pages keep the newest fetch for a duplicate key. Indistinguishable pools count once.

### Input Parameters

Supply a coin ID. Default to the first three consecutive volume-ranked pages, stopping at an earlier page with fewer than 100 rows. Request depth and contract-address pair format. A user may choose another page limit. For a historical cutoff use saved pages collected within the preceding hour. For a current question date the retrieval.

### Capability Limits

Shares represent the eligible, collected base-side sample. A missing side of depth is unknown. Quoted spread and 2% depth describe a snapshot. An executable fill for a particular size calls for a corresponding quote or order-book evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.tickers` | Coin Tickers by ID | Returns exchange and pair identifiers, converted volume, quality flags, quote times, spread and optional directional depth. | `id` — asset ID | One spot ticker on one venue per page at collection time |

Load `load_resource(id="data:market.coins.tickers")`, then call `query_data(method="rest", dataset_id="data:market.coins.tickers", params={"id":<ID>,"order":"volume_desc","page":1,"depth":true,"dex_pair_format":"contract_address"}, presentation="saved")`. Read `result.tickers`. Increment page, keep the other filters fixed and collect within ten minutes. If a later page fails, use the consecutive pages available and disclose the remaining coverage.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Base-side pair turnover | `tickers[].converted_volume.usd`, identified by `coin_id`, `market.identifier`, `base` and `target` | Rolling 24h traded USD for a venue/pair |
| Derived | Pair, exchange and top-three shares | Let D be the sum of eligible deduplicated `converted_volume.usd`. Pair share = `100 × pair USD / D`. Venue share = `100 × sum(venue pair USD) / D`. Top-three share sums the largest three venue shares. | Percent of eligible sample turnover |
| Native | Quoted spread | `tickers[].bid_ask_spread_percentage` | Percent quoted on that pair |
| Native | Directional 2% depth | `tickers[].cost_to_move_up_usd`, `tickers[].cost_to_move_down_usd` | USD to move price up 2% through asks or down 2% through bids |
| Derived | Depth coverage | Count of eligible pairs with both directional fields present, divided by eligible pair count if shown as a share | Coverage of the two-sided comparison |

> **Note** Require the target as `coin_id`, an identified venue and pair, explicit false `is_stale` and `is_anomaly`, positive converted USD volume and both `last_fetch_at` and `last_traded_at` within the hour ending at the page receipt. Count quote-side and unverified rows among exclusions. With zero eligible pairs, D and shares are unavailable. An explicitly reported zero depth is distinct from missing depth.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:spot-liquidity-and-spreads/scripts/venues.py` | Filter and deduplicate consecutive ticker pages, aggregate venue shares and select the highest-volume eligible pair per venue. |

> **Note** Call `run_python(script_path="script:spot-liquidity-and-spreads/scripts/venues.py", result_id=<page 1 result_id>, args=["--coin",<ID>], presentation="saved")`. Append `--page <result_id>` in order and `--as-of <Unix seconds>` for a cutoff. Decode `result.stdout`. For other individual pairs apply the same eligibility and deduplication rules to the saved pages and use the script’s denominator. A claim about the deepest pair across all markets requires comparing those pairs, including the ones outside the volume shortlist.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Rank venues or pairs | Where did the volume concentrate? | Rank eligible USD turnover on the same pages, show D and sample shares. Use top-three venue share to summarize concentration. | A volume-ranked first page can favor liquid markets. A full final page leaves further coverage open. |
| Compare execution conditions | Were the busiest pairs also deeper or cheaper to cross? | Within each venue take its highest-volume eligible pair. Compare spread, depth up and depth down at the quoted times. | Rank ask and bid depth separately across all eligible representatives before identifying the deepest representative in the sample. If comparing only the displayed volume leaders, state that subset. Report missing sides and retain observed values on the other side. |
| Assess a past market | What liquidity was available during an earlier move? | Check receipt times against the requested cutoff, then check the eligible quotes against their page times. | When no contemporaneous pages are available, historical venue shares and depth remain unresolved. |

## 4. Result Delivery

**Result.** Report ranked venues or the requested pairs, sample shares and the relevant spread and two directional depths. For zero eligible pairs or a missing historical snapshot state which comparison could be made.

**Rationale.** Give the coin ID, UTC collection range, number of pages, raw and eligible row counts, excluded rows and the eligible USD denominator. Cite source and calculation receipts. State which representative markets have usable depth on both sides.

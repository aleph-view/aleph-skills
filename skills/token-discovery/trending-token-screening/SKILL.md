---
name: trending-token-screening
description: Shortlist on-chain tokens from the first 20 pools on the global or selected
  network trending board. Find joint high volume and relative turnover, a volume surge
  with a price gain, and market-cap-tier price moves.
metadata:
  id: skill:trending-token-screening
  version: 1.1.1
  category: Token Discovery
---

# On-Chain Trending Token Screening

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

For “which tokens are worth watching?” and other open-ended screens, apply exactly the three default methods in section 3. Python determines the union of qualifying pools. The agent explains the measured triggers. Follow an explicitly requested window, ranking, number of positions, direction or custom condition and label it separately from the defaults.

### Applicability and Scope

Use one global or network trending-board receipt. The default population is the first 20 ranked pool positions. Reuse a matching supplied snapshot. For current data, make one market query. L4 reads one provider page, defaulting to page 1 and up to 20 positions. For a smaller sample, pass the requested count to the screening script with `--limit`. Report actual coverage. A failed query ends the screen. Historical screening requires a contemporaneous supplied snapshot.

### Research Subject

Each row represents a liquidity pool. Identify it by network and pool address and associate it with its base token. Compare pools individually when several pools for the same token appear on the board.

### Input Parameters

**Network.** Default to the global board. When the user names a chain, pass its `network` ID to the network board. Common values include Ethereum (`eth`), Solana (`solana`), Base (`base`), BNB Chain (`bsc`), Arbitrum One (`arbitrum`), Optimism (`optimism`), Polygon PoS (`polygon_pos`), Avalanche (`avax`) and Robinhood Chain (`robinhood`). If the chain name is ambiguous, ask for its network ID.

**Ranking period and pagination.** Both boards accept the optional `duration` parameter to select the trending ranking period. Supported values are `5m`, `1h`, `6h` and `24h`, with `6h` as the screening default. Pass the duration explicitly on every live request. The default `page` is 1.

“Top ten on the board” means the first ten pools in the returned order. For “top ten by traded value,” rank the agreed sample by turnover and take the first ten.

### Capability Limits

The board reports rolling window totals. Use the provider time when supplied, otherwise identify the receipt save time.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:new_trending_pools:trending_pools_all` | Trending Pools List | List ranked trending liquidity pools across tracked networks. | No required parameters | One liquidity pool per row. |
| `onchain:new_trending_pools:trending_pools` | Trending Pools by Network | Read the trending pools based on the provided network. | `network` — ID of the network to query. | One liquidity pool per row. |

Prefix the selected table ID with `data:` when using Aleph MCP. Inspect its definition with `load_resource` and retrieve the board with `query_data` using `method="rest"`, a UUID `request_id`, and `presentation="saved"`. For the default global six-hour board pass `{"duration":"6h","page":1}`. For the Base one-hour board pass `{"network":"base","duration":"1h","page":1}` to the network dataset. To screen its first ten positions, pass the saved `result_id` and `args=["--limit","10"]` to `run_python` with the screening script.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and screening use |
|---|---|---|---|
| Board | Window volume V | `volume_usd[w]` | USD traded in this pool. |
| Board | Screening valuation C | `market_cap_usd`, then `fdv_usd` | Use the first positive, finite USD value. FDV is fully diluted valuation. |
| Board | Window return R | `price_change_percentage[w]` | Signed percent, with 5 representing a 5% gain. |
| Derived | Relative turnover | V / C | Pool volume relative to the selected valuation. |
| Derived | Volume multiple | V / previous mean volume per W | Compare non-overlapping periods in equal-duration units. |
| Derived | Pool age | Snapshot time minus `pool_created_at` | Determines the longest complete measurement window and available baseline. |

> **Note** W defaults to the board period. Use the matching `m5`, `h1`, `h6` or `h24` fields. When a pool is younger than W, use its longest complete supported window up to W and label it. Compare against all eligible peers for that same window. Missing fields affect only the corresponding rule.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:trending-token-screening/scripts/screen_board.py` | Apply the three default rules and return qualifying pools once each. |
| `script:trending-token-screening/scripts/turnover.py` | Return joint top-20% volume and turnover matches. |
| `script:trending-token-screening/scripts/acceleration.py` | Return volume surges of at least 3× accompanied by a positive return. |
| `script:trending-token-screening/scripts/cap_move.py` | Return signed price moves meeting the applicable size and window threshold. |

> **Note** Run `run_python(script_path="script:trending-token-screening/scripts/screen_board.py", result_id=<board ID>)` once for the default screen. Read stdout’s `matches`; each row includes its original position, network, pool name, actual window and evidence for every matched rule. `coverage` counts hits, misses and unavailable inputs separately by rule. Use a single-method entry point for a question limited to that method. All scripts accept the same receipt, optional `--window`, `--limit` and `--prior` for saved boards. When MCP returns a calculation reference, read all matches from that saved result. Resolve pool and token addresses, when needed, from the original receipt at `result.pools[position-1]`.

For a daily history, the agent supplies the files in order from oldest to newest. Example: `screen_board.py day-1.json day-2.json day-3.json`. With MCP, use the oldest saved receipt as `result_id` and pass the rest in `args=["<day-2-id>.json","<day-3-id>.json"]`. The final file is the board to screen. The existing form `screen_board.py day-3.json --prior day-1.json day-2.json` gives the same sequence. Reuse the files already in context.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| High traded value and relative turnover | Default, every window | Both V and V/C in their respective top 20% | Trading is large in dollars and relative to the token’s current size. |
| Volume surge with a price gain | 5m, 1h and 6h with a baseline. 24h only across repeated scheduled runs. | V ≥ 3 × previous mean per W and R > 0 | The pool traded at least three times its prior pace while price rose. |
| Price move by market cap | Default, every window | Signed R and the cap/window thresholds below | Mid-cap gains or large-cap moves in either direction. |

### 1. High traded value and relative turnover

Rank V and V/C separately in descending order across distinct pools covering W. Each has its own valid denominator N. A positive reading qualifies when its entire tie group fits in the first floor(0.20 × N) positions. Both ranks must qualify. Twenty valid readings give four places. A pool missing both valuations still participates in the volume ranking when its volume is available.

### 2. Volume surge with a price gain

> **Note** The 24h rule applies only to repeated scheduled runs. Compare the latest two scheduled snapshots in the supplied sequence, 24 hours apart (±15 minutes). If either observation is missing or unusable for a pool, skip its 24h signal.

For 5m, 1h and 6h, use the 30m, 6h and 24h enclosing volume respectively. A young pool’s enclosing total covers only the time since creation. Subtract the latest window’s volume and duration before computing the prior mean.

- Prior volume = enclosing volume − latest volume.
- Prior minutes = min(pool age in minutes, enclosing minutes) − latest minutes.
- Prior mean per latest window = prior volume × latest minutes / prior minutes.

For example, if 30m volume is $50 and the latest 5m volume is $10, the prior volume is $40. At age 12m, that $40 traded over 7m, giving a 5m mean of $28.57 and a multiple of **0.35×**. At age 61m, the same $40 traded over 25m, giving a 5m mean of $8 and a multiple of **1.25×**. Use the unrounded mean for the test. Flag a pool when the latest volume is at least 3× the mean and its price return is positive. Skip the comparison if the prior duration or volume is nonpositive or a required field is missing.

For 24h, read each supplied file's rolling h24 USD volume for the same chain and pool. In input order, divide each day's volume by the immediately preceding day's volume. Accept adjacent observation intervals from 23h45m to 24h15m inclusive. A missing observation, incomplete day, zero denominator or interval outside tolerance leaves that comparison unavailable. Retain its place in the sequence. The latest pair determines the current 3× signal together with a positive latest return.

For multi-file 24h screens, `daily_volume.days` identifies the files in input order. Each current pool has one `volume_usd` and completeness flag per file, plus one `volume_multiples` entry per adjacent pair. A null multiple denotes an unavailable comparison.

### 3. Price move by market cap

Assign the tier using C from the metric table and use the return for the actual measurement window. Skip this rule when both valuations are unavailable. Boundaries are strict for returns and inclusive at the lower cap boundary.

| Screening valuation C | 5m or 1h | 6h or 24h |
|---|---|---|
| $10M ≤ C < $100M | R > +10% | R > +20% |
| C ≥ $100M | absolute R > 5% | absolute R > 10% |

## 4. Result Delivery

Label this sample “On-chain tokens” and count pools. In user-facing results and coverage messages, cite the chain, address, observation time and receipt ID. Use these evidence identifiers in place of data platform names or dashboard links.

**Result.** State the board, requested and actual coverage, time basis and windows. Include every row of `matches` for a default screen, in board order or grouped by priority. Keep the union complete when highlighting a few names. An empty list is a valid result.

**Rationale.** For the default answer, explain each pool using its returned hit fields and actual window. If full addresses are needed, read only the identity fields at its original position. Give the triggering window and readings for each pool, including both rank denominators, the actual prior duration and volume multiple, or valuation and signed return as applicable. Label FDV-based ratios and tiers explicitly when the hit’s `valuation_source` is `fdv_usd`. For unavailable comparisons outside the 24h surge rule, give coverage from the script. Finish with the shortlist, its observed triggers and coverage. Research can use the receipt, network, full token and pool addresses, window and readings for a subsequent investigation.

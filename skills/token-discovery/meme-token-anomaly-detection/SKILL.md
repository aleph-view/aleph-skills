---
name: meme-token-anomaly-detection
description: Screen the leading meme tokens on one chain, ranked by USD traded volume
  over the requested interval by default. Identify high volume and relative turnover,
  volume surges with a price gain, and valuation-tier price moves.
metadata:
  id: skill:meme-token-anomaly-detection
  version: 1.0.4
  category: Token Discovery
---

# Meme Token Anomaly Detection

For local use, follow the bundled `references/CLI.md`. Retrieve the same dataset with `aleph data query` and keep the saved receipt from `--save-dir`. Run `aleph skill run meme-token-anomaly-detection screen_board.py <board-file>` on the downloaded Skill.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Which contracts on a chain's meme token ranking show unusual trading in the requested window? Apply the same three admission rules as On-Chain Trending Token Screening. Return their union and preserve every trigger for each token.

### Applicability and Scope

Read one chain per board. Supported chain IDs are `solana`, `bsc`, `base`, `ethereum`, `arbitrum`, `hyperevm`, `robinhood`, `arc`, `stable`, `avalanche` and `elysium`. For a cross-chain scan, request each selected chain separately with low concurrency and preserve each ranking denominator. On HTTP 429, honor the provider’s Retry-After or reset time. If a timely retry is unavailable, record that chain or companion window as uncovered; keep successful boards. Each row represents a ranked token contract. Membership alone does not establish that a token is a meme coin.

### Research Subject

One observation is a token contract on one chain. The board aggregates trading for the token across its covered venues. Individual pool contributions are unavailable here. Keep the full token address for follow-up. Match Solana mints case-sensitively and EVM contracts case-insensitively. Symbols are display labels.

### Input Parameters

Use the user's chain and interval. The board defaults to Solana and 5m. For a fresh primary board, explicitly send `order_by="volume"`, `direction="desc"` and `limit=20` by default. This selects the first 20 positions by USD traded volume over the requested interval. Override each field the user specifies, including an explicit `order_by="default"`. For example, a request for the fewest swaps uses `order_by="swaps"` and `direction="asc"`. Keep the requested size (1–100) and USD filters with the receipt. The board accepts 1m, 5m, 1h, 6h and 24h. The anomaly rules support **5m, 1h, 6h and 24h**.

### Capability Limits

A result covers the actual returned sample and its timestamp. Invalid identities and conflicting duplicate observations are excluded. Missing metrics remove only the affected comparisons. A young token can use a shorter complete window covered by the token observations. Without a creation time the screen cannot confirm a complete window. Buy pressure, ownership and executable depth need separate evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:new_trending_pools:meme_trending` | Meme Trending Board | Ranked token contracts with the selected interval's volume, returns, valuation and liquidity. | Set `chain`, `interval`, `limit`, `order_by` and `direction` on the primary request. | One token on one chain at the board observation time. |

Call `query_data` with `method="rest"`, `dataset_id="data:onchain:new_trending_pools:meme_trending"`, a fresh UUID `request_id` and `presentation="saved"`. For a Solana hourly primary board, use `params={"chain":"solana","interval":"1h","limit":20,"order_by":"volume","direction":"desc"}`. Apply the ordering in the upstream request. Read `result.tokens` in returned order and keep the original `rank` of each row. A local sort of another board cannot recover this cohort. On replay, use the supplied receipt with its recorded order, positions and cutoff.

The equivalent local CLI request is:

```sh
aleph data query '{"method":"rest","dataset_id":"data:onchain:new_trending_pools:meme_trending","params":{"chain":"solana","interval":"1h","limit":20,"order_by":"volume","direction":"desc"}}' --save-dir receipts
```

The ranked board normally supplies volume for its selected interval alone. To evaluate hourly acceleration, fetch the companion at the same time with `params={"chain":"solana","interval":"6h","limit":100}` for Solana. Use the primary chain, and omit `order_by` and `direction` on the companion so it keeps its own default ranking even when the user changes the primary sort. Use `24h` for the companion to a 6h primary screen. The sample for qualification remains the original board; only matching contracts contribute companion volume. The 5m method needs 30m enclosing volume, which the rank endpoint does not return. Record its missing baseline. For 24h, use the same contract's complete 24h observation from the preceding scheduled day if available.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Selected volume and price return | `volume_usd`, `price_change_pct`; extra readings in `volume_usd_by_window` and `price_change_pct_by_window` | USD traded and signed % over the measured window. |
| Native | Valuation and liquidity | `market_cap_usd`, `liquidity_usd` | USD. Market cap is the valuation denominator. Liquidity describes market depth. |
| Native | Board rank, age and time | `rank`, `created_at`, `observed_at` | Provider position; age at the observed cutoff determines usable history. |
| Derived | Relative turnover | Window volume / positive market cap | Fraction of valuation traded in this sample. |
| Derived | Volume multiple | Window volume / prior mean volume per window | A comparison with the disjoint prior period for the same chain and contract. |

> **Note** Use each metric only in its measured interval. A token missing market cap can contribute to the volume-rank denominator even when its relative turnover is unavailable.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:meme-token-anomaly-detection/scripts/screen_board.py` | Screen one receipt, rank comparable peers, test all three rules and return evidence and coverage. |

> **Note** Use `run_python` with this Script ID as `script_path` and the current board's `result_id`. For an hourly query with a companion, pass `args=["--window","1h","--enclosing","<6h-result-id>"]`. For a daily comparison, pass `args=["--window","24h","--prior","<prior-24h-result-id>"]`. Local use accepts file paths in the same positions, for example `python3 scripts/screen_board.py hourly.json --window 1h --enclosing six-hour.json`. Use `--limit` to change the 20-entry screen.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Joint high volume and turnover | All complete supported windows | Rank volume and volume / valuation separately among eligible same-chain peers. Both positive readings must fall fully inside their top 20%, including the end of any tie. | Report both numeric ranks and denominators and the absolute USD readings. |
| Volume surge with a price gain | Usable same-token enclosing volume or prior daily receipt | Positive signed return and current volume at least 3 times its positive disjoint baseline. | Report the current volume, baseline minutes, mean and multiple. A missing comparison leaves this method unresolved. |
| Price move by valuation | Known market cap and signed return | At $10M to below $100M, gains must exceed 10% for 5m/1h or 20% for 6h/24h. At $100M or more, absolute moves must exceed 5% or 10% respectively. | Preserve the direction. The price-tier rule has no threshold below $10M. |

For a short window, subtract its volume from the enclosing total. Divide the remaining volume by `min(token age, enclosing duration) − measured duration`, then scale to one measured window. For companion boards require the same chain, token, enclosing interval and observation times within one minute; disclose the offset when interpreting a borderline result. For 24h, compare two complete days with receipt times 24 hours apart (±15 minutes). Zero volume in the baseline cannot establish a multiplier. No cross-market or cross-chain substitution is valid.

## 4. Result Delivery

Label this sample “Meme tokens” and count contracts per chain. In user-facing results and coverage messages, cite the chain, address, observation time and receipt ID. Use these evidence identifiers in place of data platform names or dashboard links.

**Result.** Give the chain, GMT/UTC cutoff, board ordering, interval, actual sample size, distinct contracts, qualifying tokens and skipped comparisons. For each qualifier include its full address, original position, measured window, all triggers and numeric benchmarks. Preserve a genuine zero-qualifier result separately from an unavailable board.

**Rationale.** Finish with the readings that admitted each contract. Preserve the original and comparison receipt IDs, chain, full contract, rank and observation window so Research can investigate a selected token.

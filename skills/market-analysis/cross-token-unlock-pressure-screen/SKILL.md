---
name: cross-token-unlock-pressure-screen
description: Rank upcoming scheduled unlocks across a fixed group by circulating supply
  and normal trading volume. Keep missing observations visible.
metadata:
  id: skill:cross-token-unlock-pressure-screen
  version: 1.0.0
  category: Market Analysis
---

# Cross-Token Unlock Pressure Screen

## 1. Definition

### Core Capability and Objective

Which tokens have the largest next 30 day unlocks relative to circulating supply?

Rank upcoming scheduled unlocks across a fixed group by circulating supply and normal trading volume. Keep missing observations visible.

### Applicability and Scope

Do the same tokens rank highest by days of usual trading volume? Fewer than two valid peers leaves the affected ranking undefined.

### Research Subject

At least two frozen coin IDs with versioned fixed unlock schedules and a common USD reference window. Use a single cutoff for all names.

### Input Parameters

Supply `ids, last_midnight, schedules, missing_charts`. Give the last common completed UTC midnight as Unix seconds less than 48 hours old. Each known schedule needs `id, version, basis, through, events` and issuer proof. Each proof needs a reviewed HTTPS `source` and the upper observation bound `known_by`. Use basis fixed with coverage through the whole horizon. Each event has unique `event` within its coin, `at` and positive token `units`. Omit unverified schedules. An empty verified event list means zero. Use an empty missing_charts array when every chart is available. Flag fictional exercises with `hypothetical=true`.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

To compare named fixed-rate releases, supply a common `scope` and each schedule's `program`. A linear event uses `type=linear, event, start, end, duration_days, allocation, method=uniform`. Both endpoints must bracket the full horizon. The allocation is the pool released across the stated duration. Compute allocation times 30 divided by duration_days. Preserve source precision and explain any date-only anchors. Omit contingent ceilings, assumptions of sale and unrelated tranches. Label the result with the selected programs, never total supply releases.

### Capability Limits

Exclude ceilings, uncertain release ranges, overlapping tranches and asset migrations. A scheduled release cannot establish a claim or sale. Reported turnover cannot establish executable depth.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | USD price and circulating supply | vs_currency=usd, ids in original order, per_page, page=1 | Coin at last_updated |
| `market.coin_charts.market_chart_range` | Coin Historical Chart Data within Time Range by ID | Rolling USD turnover | id, vs_currency=usd, from and to in Unix seconds, interval=daily | A timestamped observation |

Save one USD board covering exactly the original IDs on page one, then one chart per available ID with matching daily USD data for all seven UTC midnights ending at last_midnight. Use a board and marks at most 15 minutes old. Check issuer documents manually for scope, historical revisions, token units and complete dated coverage. Include only events strictly after cutoff through exactly 30 days later.

Check the ID with `search_datasets` and `load_resource` using the `data:` prefix. Confirm coverage, price and permission. Prefer matching saved documents. Only for approved reads use `query_data` with method `rest`, `presentation="saved"` and a fresh request UUID per distinct request. Read all local pages with `read_result`. Stop for incomplete evidence or unapproved additional cost.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Inputs | coins[].circulating_supply, current_price, last_updated and volumes[].timestamp_ms, volume_24h | Units outstanding, USD per token and rolling daily USD volume |
| Derived | Exposure ranks | Sum fixed units per asset. Divide by float and multiply by 100. Separately divide units times price by median reported volume for seven days | Percent and volume-equivalent days. Higher ranks first with equal values sharing rank |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:cross-token-unlock-pressure-screen/scripts/analyze.py` | Rank upcoming scheduled unlocks across a fixed group by circulating supply and normal trading volume. |

> **Note** Use `run_python` with the script ID as `script_path`. Supply the first saved document as `result_id` and each further ID as a separate `--add ID` pair in order. For CLI execution use `aleph skill run cross-token-unlock-pressure-screen analyze.py FIRST_FILE` with the same flags and files named by ID with a JSON extension in the same directory. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Supply ranking | Which tokens have the largest next 30 day unlocks relative to circulating supply? | Use only a positive circulating denominator and confirmed schedule | Keep peers lacking circulation on the original list without a float rank |
| Volume comparison | Do the same tokens rank highest by days of usual trading volume? | Require seven aligned observations, a positive median and a valid price | Fewer than two valid peers leaves the affected ranking undefined |

## 4. Result Delivery

**Result.** Give both rankings with eligible counts, missing inputs, versions, event IDs, marks and observation window. Explain divergences between float and volume exposure.

**Rationale.** Fewer than two valid peers leaves the affected ranking undefined. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

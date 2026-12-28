---
name: trending-asset-screening
description: Rank major coins and altcoins by global search interest. Compare the
  latest complete ranking with the previous complete ranking in your series.
metadata:
  id: skill:trending-asset-screening
  version: 2.1.4
  category: Token Discovery
---

# Major & Altcoin Discovery

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence. The caller stores the latest valid calculation ID per series and passes it to the next session as `--previous-report`. Preserve that ID when an observation fails or has incomplete coverage.

## 1. Definition

### Core Capability and Objective

Read the latest global coin search ranking. The universe is the search board, irrespective of market-cap rank. Neither the top 100 by market cap nor a 1-hour or 24-hour price-mover list defines membership. Rank 1 leads. Show the full observed ranking by default, or a requested top N. A coin retains its place regardless of the size or direction of its price change, its trading volume or missing market fields.

### Applicability and Scope

Use the coin rows from the default global board, up to 15 assets. Search popularity describes the trailing 24 hours. The source documents a 10-minute cache/update frequency. The user chooses whether and when to sample. The polling interval, the upstream refresh and the native rolling statistics measure different things.

## 2. Data & Metrics

### Data Sources

| Dataset | Request | Evidence |
| --- | --- | --- |
| `data:market.trending.search` | One REST read with empty parameters per observation. | Exact coin ID, native search rank, source observation time when available and otherwise retrieval time. |

Use the asset's string `id` across scans. Search rank is `score + 1`; use returned position if the score is absent on a complete board. On a partial board keep an unranked observation available, mark its global rank unknown and label the board incomplete. Keep the symbol, price in USD, signed rolling 24-hour price change, circulating cap and rolling 24-hour USD turnover when supplied. Preserve missing values. Summing rolling volumes would double-count overlapping windows.

## 3. Execution Method

### Research Workflow

1. Load the dataset and fetch a fresh saved receipt with `query_data(method="rest", dataset_id="data:market.trending.search", params={}, presentation="saved")`. Include a new request UUID for a billed read and reuse that UUID on a retry. Use an existing receipt only for an explicit replay.
2. Call `run_python` with `script_path="script:trending-asset-screening/scripts/screen.py"`, the board’s `result_id` and `presentation="saved"`. With no script arguments, this returns the current board in search-rank order. For a shorter display pass `["--result-limit","3"]`.
3. For a user-scheduled series pass `["--mode","scheduled","--series-id","watch-a"]`. On later runs add `["--previous-report","<prior calculation ID>"]`. Use a separate series ID for each independent watch. A one-time report for the same series or a historical default-board report can seed a baseline. Use the previous valid report across arbitrary intervals.
4. Compare only two complete, valid 15-coin boards in the same series. Join by exact coin ID. Report both actual timestamps, entries, exits, repeat appearances and old and new ranks. A positive rank gain means the coin rose. The first complete board establishes a baseline. Keep that checkpoint on a failed, stale, empty, incomplete or conflicting read. Partial rows can describe observed coins only. A duplicate receipt or cached board yields no new signal. A fresh complete observation with the same ranks produces `unchanged`, including when prices or volume moved.
5. Identify the board by its public label, “Major Coin and Altcoin Search Ranking”. Translate that label into the reader’s language. Use the same label when replaying older receipts. Keep data-provider names in internal diagnostics. Cite the board receipt, coverage and retrieval time. Distinguish supplied source observation times from receipt times. Report price and traded value as context. Label interpretations separately. The script returns `has_rank_changes` and comparison evidence. Notification rules belong to the user's workflow. Suppress duplicate notifications.

### Downloaded Skill and local CLI

Install the Skill with `aleph skill install trending-asset-screening`. The CLI uses the same script and result format as MCP. Run the following commands in the cloud or on a computer with the Aleph CLI installed. Give the CLI an authorized API key for the data read.

```sh
aleph data query --save-dir results '{"method":"rest","dataset_id":"data:market.trending.search","params":{}}'
aleph skill run --save-dir results trending-asset-screening screen.py results/<board_id>.json
```

For a series, use the same result directory and series ID across runs. Replace placeholders with the IDs returned by the CLI. The first run omits `--previous-report`.

```sh
aleph skill run --save-dir results trending-asset-screening screen.py results/<latest_board_id>.json --mode scheduled --series-id watch-a --previous-report <previous_calculation_id>
```

## 4. Result Delivery

**Result.** Lead with the coin at search rank 1 when that rank is observed. Give the UTC timestamp, whether it is the source observation or retrieval time, the board receipt, coverage and the number of coins observed out of 15. List the displayed coins in ascending search-rank order. Show the full observed board by default. For a requested top N, state how many rows are displayed.

| Search rank | Name, symbol and exact coin ID | Price (USD) | 24h return (%) | Market cap (USD) | 24h traded volume (USD) |
| --- | --- | --- | --- | --- | --- |
| Rank 1 first, unknown ranks last | Keep the ID for follow-up | Observed price | Signed change | Circulating cap | Rolling volume |

**Rationale.** Search rank determines the order. Use price and volume as context and mark missing values or unknown ranks as unavailable. For a series comparison, use both complete boards even if the display is shorter. Give both UTC timestamps with their time basis and both receipt IDs. List entrants with their current rank, exits with their previous rank, and retained coins with their old and new ranks. A move from 7 to 3 is a gain of four places. A first complete observation establishes the baseline. Report a duplicate read separately from a fresh, unchanged ranking.

On a partial board, show only observed coins and label coverage incomplete. On an empty, failed, stale or conflicting read, give the status and timestamp when available. Keep the last valid baseline and report no inferred entries or exits. Pass the selected coin ID and calculation receipt to Research for follow-up.

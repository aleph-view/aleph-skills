---
name: token-discovery
description: Find tokens on the on-chain and Meme boards, the major coin and altcoin
  search board, or both. Carry selected rows into Token Analysis for a full investigation.
metadata:
  id: task:token-discovery
  version: 1.0.2
  category: Market
---

Use [workflow parameters](references/parameters.json) to check inputs. Load the named task with Aleph MCP before starting a new run.

# Token Discovery

Version 1.0.2

## 1. Research Objective

### Research Question

Which tokens stand out in the requested population, what placed each on its board, and, for a full research request, does independent evidence support that observation?

### Intended Decision

Help the reader choose candidates for follow-up. A shortlist ends at screening. A full investigation follows the selected rows into Token Analysis in the same request.

### Research Goals

Resolve the population, measure each requested board on its own terms and investigate selected findings when requested.

### Expected Outcome

An ordered result for each board with coverage, followed by evidence-linked findings for investigated candidates.

## 2. Research Scope

### 2.1 Research Population

Resolve the population before loading any Skill or reading any board. Use the user's words, then an unambiguous prior selection or supplied board. If the scope is still unclear, ask once in the user's language, “Which should I look at: on-chain tokens (including Meme), major coins and altcoins, or both?” Wait for the answer. A generic “find trending tokens” leaves this choice open.

### 2.2 Input Contract

| Setting | Values and defaults | Effect |
| --- | --- | --- |
| Population (`scope`) | `onchain`, `market`, `both`; clarify when unresolved | On-chain includes ranked pools and Meme contracts. An explicit Meme-only or pool-only request narrows that branch. Both runs the two populations independently. |
| On-chain settings | `networks`, `discovery_source`, `board_interval` or its alias `window`, `scan_limit`, `metrics`, `measurement_window`, `comparison_window`, `board_receipts` | Default to 6h and the first 20 positions per board, global pools and Solana-only Meme. Honor named supported chains and the effective window of each row. |
| Market settings | `board_receipt`, `execution_mode`, `series_id`, `previous_report`, legacy `direction` | Default to one global observation of up to 15 coins ranked by search interest over the trailing 24h. Compare complete, dated observations in the same series. |
| Delivery | `question`, `depth` (screen or full), `result_limit`, `investigation_limit` | A ranking or shortlist ends at screening. A full study continues from the selected rows. A zero investigation limit ends at screening. A display limit changes only presentation. |

For `discovery_source`, use `onchain` for ranked pools, `meme` for ranked contracts or `both` for both boards. Treat older `onchain_token` and `geckoterminal` inputs as pool selections, and `meme_token` and `gmgn` as Meme selections. This setting applies only to the on-chain branch.

### 2.3 Default Research Configuration

An unresolved population requires clarification. Within a resolved scope, use the applicable board defaults above. A first scheduled market read establishes its baseline. The original per-board receipts control historical replay.

### 2.4 Coverage and Time Boundaries

Record requested and returned positions, distinct identities, original cutoff or retrieval time, rules assessed and missing comparisons per board. For a historical request use contemporaneous saved observations. A failed board leaves its population unknown. Continue with other requested boards.

## 3. Research Decomposition

| Stage | Business question | Required work | Completion condition |
| --- | --- | --- | --- |
| Scope | Which population did the reader ask about? | Resolve or ask before any board call. | The selected branches are explicit. |
| Screen | Which members or pools qualify on each board? | Run the applicable Skills and retain their full ordered outputs. | Every requested board has a result or a coverage gap. |
| Investigate | What explains the selected row? | For a full study hand off original evidence to Token Analysis and obtain the relevant independent measurement. | Each selected row has a finding, gap or documented reason to stop. |

## 4. Skill Orchestration

| Skill ID | When to use it | Input | Result used by Research |
| --- | --- | --- | --- |
| `skill:trending-token-screening` | On-chain pool discovery | Global or named network board, original ranking period and any matching comparison receipts | All qualifying pools in board order, actual windows, triggers, readings and coverage. |
| `skill:meme-token-anomaly-detection` | Meme discovery within the on-chain population | One board per selected chain with any matched companion receipt | All qualifying contracts, original positions and per-rule coverage. |
| `skill:trending-asset-screening` | Major coins and altcoins | Global coin search board and optional previous valid report in the same series | Search-ranked coins and any confirmed entries, exits or rank changes. |

### Stage Handoff Requirements

Preserve the source board and calculation receipt IDs, original rank, UTC cutoff and time basis, actual measurement window, method, readings, units and comparison. For pools include network, full token and pool addresses and target side. For Meme keep chain and contract even if no pool was observed. For market rows use the exact coin ID, native search rank and any dated rank change. A symbol alone cannot join populations.

## 5. Research Workflow

For MCP data reads and calculations that feed this workflow, use `presentation="saved"` on `query_data` and `run_python`. Keep the returned `result_id`. Read the JSON body in the first MCP text block. A preview identifies its collection and coverage. Run each calculation on the full saved input. For evidence missing from a preview, follow `read_full` and each `next_read` with `read_result` using the same MCP connection. Concatenate document pages in byte-offset order. For a scheduled market series, the caller stores the last valid calculation ID per account and series and passes it as `previous_report` on the next run, including in a new session. Keep that ID on a failed, incomplete, stale or duplicate observation. A first valid board establishes the baseline.

1. **Resolve scope and depth.** Use the scope decision above. An explicit selection on a saved board can proceed directly to Token Analysis with its evidence. Preserve a user's requested network, order, limits and cutoff.
2. **Screen each requested board once.** On-chain runs the pool and Meme Skills unless narrowed. Market runs the search-rank Skill. Both runs all applicable boards separately. Reuse matching receipts. Record unmeasured, empty and failed populations separately. Complete all requested screens before allocating investigations.
3. **Select and hand off.** Preserve board order, full qualifying sets and separate denominators. An explicit selection takes precedence. For full research investigate all selected qualifiers by default. Apply an explicit investigation limit once across the request; for both populations without a stated priority, alternate by within-population order, starting with the first requested population (on-chain first if the user gives no order). On-chain retain each pool's evidence and group matching chain and contract for one investigation. Cross-population identity requires a verified mapping.
4. **Complete full research.** Invoke `task:token-analysis` with each selected identity, original evidence and the user's question. Run only the specialists needed to test it. Reuse the original board and calculation; never rerun a shortlist to reconstruct rank or admission. A missing receipt limits attribution to the original screen. A missing deep measurement leaves the original selection intact.
5. **Deliver.** For screening, stop with the ordered rows and coverage. For full research attach the independent finding, actual calls, evidence and remaining uncertainty to each investigated row. Distinguish candidates outside an explicit investigation limit.

### Exception Handling

A branch with no evaluable comparisons is inconclusive. If nothing qualifies, finish with the actual coverage. If one investigation fails, keep the selected row and continue the remaining investigations.

## 6. Deliverables & Evidence

### 6.1 Report Structure

Give one block per board, naming its population, scope, actual window, cutoff, coverage and selected count. Use the public label “Major Coin and Altcoin Search Ranking” in the reader’s language for the market board, including historical reports. Cite the receipts for provenance. List rank, identity, trigger or search position, values, units and source and calculation receipts. A market rank measures search interest. A pool signal describes that pool. Report full-research findings alongside the original readings with the supporting or conflicting evidence, its time, the Skill used and outstanding gaps. Report an inconclusive branch even when another branch succeeds.

### 6.2 Required Counts

For each board record requested and observed positions, distinct identities, evaluable rows, qualifiers or ranked coins, selected rows, completed investigations and pending rows. Keep contracts, pools and market coins in their own units.

### 6.3 Evidence Requirements

For each selected row retain its original timestamp, identity, board and calculation IDs. Attach each independent observation and its receipt to the claim it tests.

### 6.4 Conclusion Requirements

Answer which candidates stood out in the agreed scope. For a full study, state what was verified, what remains open and which observation would change the conclusion.

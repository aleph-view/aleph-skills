---
name: token-analysis
description: Investigate a named token or a candidate carried from discovery. Select
  on-chain or market specialists from the question and verify the finding against
  its original evidence.
metadata:
  id: task:token-analysis
  version: 1.0.2
  category: Market
---

Use [workflow parameters](references/parameters.json) to check inputs. Load the named task with Aleph MCP before starting a new run.

# Token Analysis

Version 1.0.2

## 1. Research Objective

### Research Question

What happened to the selected token in the specified market and window, and which measurements support or weaken the proposed explanation?

### Intended Decision

Answer the original question about one identified asset. A direct request starts with the asset. A discovery follow-up starts with the saved row and its evidence.

### Research Goals

Verify the identity, select evidence that answers the question and test the main competing explanation when feasible.

### Expected Outcome

A dated answer about the specified asset and market, with the measurements that support it and the remaining uncertainty.

## 2. Research Scope

### 2.1 Research Population

Use a network and token contract, a pool and target side, an exact market coin ID, or a name that resolves to one asset. Ask for the missing identifier when a ticker has several plausible matches. Use the question to choose pool-level, contract-level or cross-market analysis. When the user asks for both perspectives, verify the identity mapping and report each market separately.

### 2.2 Input Contract

| Setting | Accepted inputs | Resolution |
| --- | --- | --- |
| On-chain identity | `token`, `network`, `pool`, `side` | Verify the full contract and chain. Confirm pool membership and side before a pool-specific conclusion. |
| Market identity | `coin_id`, `asset`, or `platform` and `contract_address` together | Verify the exact coin ID and any platform mapping. Multiple supplied identifiers must agree. |
| Selection | `discovery_report` and optional on-chain `screening_evidence` | Reuse the original row, rank, UTC cutoff, time basis, signal, comparison, values and calculation. Preserve a Meme contract-only selection until a pool can be independently verified. |
| Question and time | `question`, `study_period` or `start` and `end`, optional `benchmark_ids` | A question about the original signal uses its original cutoff. A question about subsequent events uses a separately dated interval. Explicit dates take priority. |

Use the recorded window and cutoff for a discovery follow-up. The market and on-chain defaults apply only to a new general study. Select specialists from the question and verified identity. The first listed Skill does not determine the branch.

### 2.3 Default Research Configuration

For direct analysis use the supplied subject and question. For full research carry the selected identity and original evidence forward. Explicit inputs take precedence over resolved context and branch defaults.

### 2.4 Coverage and Time Boundaries

For an open on-chain review, use the latest covered completed 24h and a comparable prior window when available. For an open market review use the last seven days ending at the last completed UTC hour and a trailing 24h view. Scope each observation to its actual market and time. Record short history, unavailable comparisons and incomplete attribution.

## 3. Research Decomposition

| Stage | Business question | Required work | Completion condition |
| --- | --- | --- | --- |
| Identify | Which asset, market and period does the question concern? | Resolve the identifier or match a saved row by exact identity. | Verified subject or a precise clarification. |
| Test | Which measurement would answer the question? | Choose the matching specialist below and reuse compatible receipts. | An independently measured result with matching coverage, or a named gap. |
| Explain | Which explanation survives the comparison? | Test a competing explanation when it would change the answer. | A supported conclusion with dates and limits, or an explicitly unresolved question. |

## 4. Skill Orchestration

| Skill ID | When to use it | Input | Result used by Research |
| --- | --- | --- | --- |
| `skill:onchain-token-deep-analysis` | An on-chain investigation or a selected pool or Meme contract. | Token, pool or matched discovery row, question and cutoff. | Verified subject and selection of the analysis needed. |
| `skill:token-basic-information-analysis` | A profile request, or missing identity or market facts. Identity verification is required every time. | Original identifier, network, side if known and any prior receipt. | Verified chain and address, pair and target side where relevant, requested fields. |
| `skill:price-performance-analysis` | Every open market review and any question about a move, volume or event impact. | Verified pool, target side, closed USD candles and comparison windows. Reuse candles across methods. | Dated price path, return, drawdown and comparable turnover. |
| `skill:buy-sell-pressure-analysis` | Directional flow, trade size, buyer or seller attribution, or unexplained turnover. | Verified market, target contract or mint and UTC window. Add a reference for a change question. | Directional dollars and units, net buyers or sellers, participation and concentration by address or venue. |
| `skill:holder-position-analysis` | Ownership concentration, retention, or whether identified participants held positions before or after the move. | Supported network, token, dated snapshots and any fixed cohort. | Matched balances, rank changes and observed coverage of the cohort. |
| `skill:pool-liquidity-analysis` | Pool concentration, local price divergence, or suspected liquidity additions or withdrawals. | Verified token for pool distribution, or pool, both assets and UTC interval for LP events. | Observed turnover shares and pool reserves, or gross and net LP principal per asset. |
| `skill:execution-cost-analysis` | A sized swap, route, fee, slippage or particular fill is at issue. | Network, input and output assets, amount and quote time, or a transaction. | Sized quote or reconciled fill and fees. Realized slippage needs the original quote. |
| `skill:token-security-review` | General review of a confirmed new issue, explicit risk question, or specific deployment, authority or transfer concern at any age. | Verified contract or mint, chain and relevant observation time. | Dated permissions, controlling authorities, holder implications and missing coverage. |
| `skill:token-narrative-analysis` | Project or news question, introduction to a new or unfamiliar token, recent developments for a familiar asset, or a dated lead for a move. | Verified asset, reusable metadata, question and cutoff. | Sourced introduction or dated developments tied to this token, its protocol or its underlying asset. |
| `skill:asset-identity-and-valuation` | Identify the requested major coin or altcoin across markets before comparing prices. | Identifier, USD markets, applicable valuation cutoff and optional discovery report. | Verified ID, platform mappings, dated valuation and optional original discovery selection. Ambiguous identity returns the candidates before further calls. |
| `skill:relative-returns-and-drawdowns` | Measure returns, drawdown, benchmark divergence or the reaction to an event. | USD histories for the subject and each requested benchmark, study bounds and any verified peg. | Period returns, sampled drawdown and the strongest comparable intervals of relative gain and loss with actual times. |
| `skill:trading-volume-and-turnover` | Establish the baseline for an open review or test a claim about activity. | Target USD chart, cutoff and baseline days. | Observed rolling dollars, dollar change, circulating cap and count of valid baseline days. |
| `skill:spot-liquidity-and-spreads` | Test concentration, spreads or depth when trading quality matters to the question. | Consecutive base-side ticker pages and the relevant snapshot cutoff. | Timestamped venue shares and pair quotes with an eligible sample denominator and missing depth. |
| `skill:news-and-event-impact` | Investigate a stated news claim, or search for a public event around a localized relative move whose cause is in question. | Dated news or verified primary notices, asset ID and study window. | Deduplicated leads, verified source and event times for the price calculation. |
| `skill:funding-basis-and-open-interest` | Investigate funding, futures basis or changes in open interest when the question or a dated contract observation points to leverage. | Coin-filtered perpetual or futures snapshots, plus any matched earlier observations. | Contract and venue counts, funding or basis, and comparable OI changes where supported. |

### Stage Handoff Requirements

Carry exact identity, original question, pool and target side where applicable, cutoff, comparison, measurements and source and calculation receipts to each selected specialist. Keep original ranking evidence distinct from independent observations. A discovery report supplies selection context. Do not request or screen any leaderboard in this task.

## 5. Research Workflow

For MCP data reads and calculations that feed this workflow, use `presentation="saved"` on `query_data` and `run_python`. Keep the returned `result_id`. Read the JSON body in the first MCP text block. A preview identifies its collection and coverage. Run each calculation on the full saved input. For evidence missing from a preview, follow `read_full` and each `next_read` with `read_result` using the same MCP connection. Concatenate document pages in byte-offset order.

1. **Resolve the subject.** For an on-chain request use the on-chain entry Skill. Reuse established identity evidence and load Basic Information for missing facts. For a market request use Asset Identity and Valuation and pass the saved discovery calculation when provided. Match on full identity, never ticker alone. When the original evidence is unavailable, label the selection unverified and continue only with supported identity and scope.
2. **Choose a measurement from the question.** For an on-chain price or turnover signal, test the original pool with closed candles. For flow, holders, liquidity, execution, permissions or project events, select the corresponding Skill directly. For a market price question use aligned returns and drawdown; for activity use rolling dollar volume and its baseline. Spread, catalyst and leverage questions route to their own specialists. A general market review starts with price and turnover using one shared chart. A comprehensive request covers the requested dimensions and relevant asset-specific risks.
3. **Gather independent evidence.** Use the original board row to explain why the token was chosen, and dated independent data to answer the follow-up. A different candle endpoint may locate a move without exactly verifying a rolling return. A Meme contract-only signal can support contract-level analysis; verify an appropriate pool and side before any pool-specific claim. For a historical event keep later quotes, permissions and news separately dated.
4. **Reconcile and stop.** State whether the evidence supports, weakens or leaves open the original interpretation. Pursue another Skill only for a concrete unresolved question or an explicit requested dimension. Reuse matching identity, candles and chart receipts. Stop when the question is answered, coverage runs out or further calls cannot discriminate between explanations.

### Exception Handling

Ask for clarification on an ambiguous subject. Missing original evidence limits claims about selection. If an independent source fails, report the measurements already obtained and the part of the question still open.

## 6. Deliverables & Evidence

### 6.1 Report Structure

Lead with the answer and the verified asset, market and UTC interval. Give the original selection and readings, independent measurements with units and denominators, competing evidence, conclusion strength and the main unresolved question. Include the Skills actually invoked with the source and calculation receipts for each material claim. For a direct analysis, report the supplied subject and evidence without inventing a board rank. A plan-only request ends with the verified scope, intended checks and missing inputs.

### 6.2 Required Counts

Record subjects verified, investigations completed and the denominator behind each material measurement, such as observed candles versus expected bars or venues with usable quotes.

### 6.3 Evidence Requirements

For every material finding include the identity, period, readings with units and the relevant source and calculation IDs. Distinguish direct observations from explanations and record any contrary evidence.

### 6.4 Conclusion Requirements

Answer the original question, state the confidence supported by the observed coverage and name the missing observation that could change the answer.

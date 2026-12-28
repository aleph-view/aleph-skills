---
name: onchain-token-deep-analysis
description: Investigate one named on-chain token, DEX pool or saved screening candidate.
  Verify its identity and select price, turnover, trading flow, wallet, holder, liquidity
  or project news evidence to answer the question.
metadata:
  id: skill:onchain-token-deep-analysis
  version: 1.2.3
  category: On-chain Analysis
---

# On-Chain Token Deep Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Explain what happened to one token in its verified market, which observations support an explanation and how far the evidence reaches. Reuse verified identity or resolve it with `skill:token-basic-information-analysis`. Load each specialist through `load_resource(id=…)` when its result is needed. An explicit question sets the scope. Project background or news requires a verified contract or native identity and `skill:token-narrative-analysis`. A profile request ends with the requested facts. A plan-only request ends with the investigation question, proposed evidence, comparison and gaps.

### Applicability and Scope

Direct entry accepts a token or pool. A follow-up such as “What drove the second token's spike?” starts with the selected row in the original answer. Resolve its cited market and cutoff before retrieving evidence. An original-signal question ends at that cutoff. A “since then” question starts there.

### Research Subject

Verify the network and full contract, mint or native asset. For pool analysis, also verify both contracts and the target side. Retain the original case for non-EVM addresses. If a symbol matches multiple tokens or the pool alone leaves two possible assets, present the alternatives and resolve the intended subject. Use the requested or originally screened pool. If choosing a venue, cite the activity, history or liquidity evidence for that choice.

### Input Parameters

Use `token` or `pool`, with optional `network`, `side`, `question` and `study_period`. For an open review, start with price and turnover in the latest completed 24h and the preceding comparable 24h where available. Honor an explicit period or original signal window first.

For a discovery follow-up, read `discovery_report` if supplied. Match the network, full contract and pool. In a pool board, use `result.pools` and the base token relationship. For a saved script calculation, check the exit code and parse the JSON in `result.stdout`. An audited pool page has `rows` with `network`, `token_address`, `pool_address` and `page_position`. Legacy token screens and new-launch reports can have `tokens`, and older watchlists have `candidates` and `additional_candidates`. Preserve the recorded side for a launch candidate. Carry the caller's `screening_evidence` (rank if known, observation UTC, ranking and measurement periods, metric, reading, unit, benchmark and reason). A listed row establishes board membership. Establish qualification from the stated rule and inputs. Where the receipt is inaccessible, label the original selection unverified and continue with an independently resolved subject. A conflicting identity requires resolution before using the selected row.

For a current trending screen, `discovery_report` identifies the original board. When `screening_evidence.calculation_receipt` is supplied, read that calculation's successful stdout and match `matches[].position` and network to the original board row and its full addresses. Carry every field in the matched `hits` into the relevant comparison, including effective window and valuation source. Reuse observations across hits on the same pool. For new launches, read the final `tokens[]` row with `status=qualified` and its recorded side and dates from the launch calculation.

### Capability Limits

Pool turnover, token-wide holder snapshots and current permission scans have different coverage. A current profile can verify stable identifiers. Historical market, balance and permission claims need evidence dated for their respective periods. Preserve missing or unsupported branches alongside verified results.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:tokens:metadata` | Token Metadata by Address | Exact identity for the profile | `network` is the provider network ID and `address` the token contract or mint | One token on a network |
| `onchain:pools:info` | Pool by Address | Pair membership and venue context | `network` identifies the chain and `address` the pool | One pool at observation |
| `onchain:charts:pool_ohlcv` | Pool OHLCV Chart by Pool Address | Historical prices and USD turnover | `network`, `pool_address` and native candle `timeframe` | One pool candle per interval, keyed by opening time |

Use the profile Skill's search and exact lookup instructions. For price and turnover request USD candles for the verified token side. Load the price and volume Skill once. Reuse its saved USD candles across methods when the pool, settings and windows match. Each specialist documents its additional contracts, retrieval method, computation and supported networks.

For a question about individual transactions, use the following source when the requested period is covered.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:trades_liquidity_events:pool_trades` | Trades by Pool Address | Target-leg execution prices, token addresses, timestamps and transaction hashes | `network` identifies the chain and `pool_address` the exact pool | One swap event, with potentially several events per transaction |

Read `result.trades` over the requested period. Check filters and page coverage, following `context[0].next_cursor` when available. To measure how much of a rise occurred in a few transactions, align the opening price, order the target-leg execution prices, and group consecutive price changes by transaction hash. Report a share of gross gains only if the event order, priced coverage and positive-gain denominator can be established. Candles alone locate changes to intervals.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Derived | Period return | `100 × (last.close / first.open − 1)` from closed candles with the requested endpoints | % change in the target token's USD price in this pool |
| Derived | Additional turnover | `sum(target candles[].volume) − sum(reference candles[].volume)` | USD change between equal, disjoint covered periods |
| Derived | Change in buy share | For each period compute `100 × buy_USD / (buy_USD + sell_USD)` from target-oriented priced swaps, then subtract the reference share | Percentage points. Report the dollars on each side to explain the change. |

> **Note** Keep actual endpoints, coverage and units. A missing candle can leave a measurable endpoint return while preventing a full-window turnover comparison. A zero denominator leaves a percentage undefined. For a replay, record whether the cutoff comes from a provider observation, retrieval or file save. Use a specialist's verified-capture option only when provenance independently establishes an original live capture. With unverified closing times, label arithmetic on returned rows provisional.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Profile · `skill:token-basic-information-analysis` | Every entry | Verify exact metadata or native identity. For pool questions reconcile pair membership, supplied side and the original row. | Deliver the verified subject or the specific ambiguity. |
| Project background, announcements and news · `skill:token-narrative-analysis` | What does this project do, what has it announced, or what news concerns this token? | Start with exact token metadata. Check the linked site, dated releases or independent reporting as needed. X feeds are unavailable. A listed handle cannot verify a post. | Return a short introduction or attributed, dated developments. State any gaps in coverage. |
| Price and trading volume · `skill:price-performance-analysis` | How did price move, did more dollars trade, or did heavy trading accompany the move? | Use the price path, matched turnover windows or both. Trace returns and drawdowns, rank incremental bars and date runs above the reference level. | Report the requested price or volume result, or pair the return with the turnover multiple for a rally or selloff. |
| Buys, sells and trading wallets · `skill:buy-sell-pressure-analysis` | Which side led, which wallets took part, and where did they trade? | Use one market window for directional totals and cadence, size or price bands, ranked net buyers and sellers, wallet groups, or venue and pair shares. Add history for changes and repeat trading. | A higher buy share can coincide with lower buy dollars. Use address counts and ranked shares to explain participation. |
| Positions · `skill:holder-position-analysis` | Did holders retain balances or concentration change? | Compare dated balances for a fixed opening cohort using the same token and denominator. Check whether the candidate addresses are observable in both snapshots. | An exit from the top 100 leaves the later balance open unless the underlying holder data covers it. A sale needs trade evidence. |
| Liquidity · `skill:pool-liquidity-analysis` | Where did trading concentrate, or did liquidity providers add or remove capital? | Compare the observed pools' turnover shares and reported reserves. For principal flow, inspect dated LP additions and removals from the same venue. | Report net amounts per asset. A change in reserve value alone leaves the cause open. |
| Execution · `skill:execution-cost-analysis` | What did a specified fill cost, or what would a sized swap quote now? | Supply input, output, amount and timestamp or the transaction. Realized slippage also needs the original quote. | Date current quotes separately from historical fills. |
| Permissions · `skill:token-security-review` | Could an authority change supply or restrict transfers? | Check dated chain or provider evidence for this exact contract. | Report the authority, practical effect and observation time. |

For an open review, verify identity and measure price and turnover. Choose the other specialists from the asset and the findings:

- **Established contract.** Keep the profile brief. Compare with a relevant benchmark and check dated recent developments through Narrative. For canonical WETH, use independent ETH pricing first. A divergence warrants checking another venue and local liquidity. Use Security for an explicit risk question or evidence of a contract or transfer issue.
- **New issuance or unfamiliar project.** Introduce an unfamiliar project from verified materials. For a confirmed new issue, also run Security and date its findings, subject to network and historical coverage. A new pool, small cap or unfamiliar symbol alone leaves issuance age open. An unverified deployment using a familiar ticker deserves its own contract check once the intended asset is resolved.
- **Observed move.** Date a rise or decline and compare it with the benchmark where available. Investigate buy-side breadth or concentrated buying on a local rise, increased selling or fading buying on a local decline, and trade count, size or repeated participation when turnover surges at a flat price. Use a dated event, holder cohort or LP flow when it can distinguish the explanations. Follow the same participants forward only when later observations are in scope. Quiet price and turnover can finish with the asset-specific findings.

For a focused or compound request, answer each part and identify any missing observation. A news-only question ends with dated developments. A question about their impact also needs the measured move and the order of events.

## 4. Result Delivery

**Result.** For project background or news, give the requested introduction or dated developments with links. For market behavior, identify the asset and venue, describe the move, explain who or what contributed where evidence allows, and state which behavior persisted within the study period. Give the supported judgment and the observation most likely to change it. A focused question can finish with its measured answer.

**Rationale.** Cite each finding's source or calculation receipt, actual UTC window, unit, benchmark and coverage. For a selected candidate show the original screening reason next to its independent check. Mark subsequent evidence with its own date.

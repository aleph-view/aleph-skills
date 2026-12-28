---
name: buy-sell-pressure-analysis
description: Analyze executed DEX buys and sells for a token in one UTC window. Measure
  totals and timing, execution sizes and prices, leading net buyers and sellers, buy-only
  and sell-only wallets, returning buyers, and venue or pair distribution. Add a comparison
  or history window for changes or repeat participation.
metadata:
  id: skill:buy-sell-pressure-analysis
  version: 2.7.2
  category: On-chain Analysis
---

# DEX Buy and Sell Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Measure which side traded more, when and at what sizes or prices, which addresses participated, and where execution occurred. A single interval answers these questions. Introduce another interval when the question asks about change or trading history.

### Applicability and Scope

Analyze one specified DEX pool or the target token across the provider's indexed DEX pools on one chain. Preserve the pool selected by Research or named by the user. For a token-only request state which indexed spot venues the selected source covers. Report the selected scope with the answer.

### Research Subject

One executed swap step involving the target contract or mint. A swap into the target is a buy and a swap out of the target is a sell. A routed transaction can contribute several steps. One side's USD notional counts once per step.

### Input Parameters

Use the chain, full target contract or mint and one half-open UTC window [start, end). For an open-ended recent request use the latest covered completed UTC hour and state it. Preserve a specified pool and verify its protocol-specific key. For a change question use the requested reference or the preceding equal-length interval. Use disjoint periods with the reference first and state both dates. For repeat or follow-up questions record the cohort and its observation bounds.

### Capability Limits

Trade records measure executed activity on the selected venues. USD volume can change with the token price or the number of tokens traded. Claims about net capital flows, wallet accumulation or unfilled orders require separate evidence.

Use Trading.Trades only within verified coverage. Report addresses only when the source identifies the participant. If coverage or attribution is insufficient, report the gap.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `l4:bitquery.Trading.Trades` | Trading.Trades | Bitquery's recent multi-chain DEX executions, including provider side, pair, time and quote-leg USD. Rolling history of approximately 30 days. | Chain, target token, requested UTC window(s) and optional pool. | One provider-indexed trade row before spot filtering and duplicate checks. |


### Metric Definitions

Use one source throughout the requested scope. Normalize direction relative to the target. For each window let B be total priced buy USD and S total priced sell USD. Keep the provider's decimal token quantities, priced USD, attributed address and venue keys separate.

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Bitquery execution | `Block.Time`, `Side`, `Pair.Token/QuoteToken.Address`, `Amounts.Base/Quote`, `AmountsInUsd.Quote`, `Trader.Address`, `Pair.Market.ProtocolFamily/Protocol`, `Pair.Pool.Id` | Reverse side and swap leg roles when the target is the quote token. Count USD once. |
| Derived | Buy/sell totals and cadence | Per side and time bin, count all steps and positive-USD steps, sum positive USD and separately sum available positive target quantities. Buy share = B / (B + S), balance = B − S. | USD, target units, steps and %. State coverage for USD and quantity. Compare bins with the same duration. |
| Derived | Execution size and price bands | Side mean = priced USD / priced steps. Group each execution by its USD size or by its counter units / target units at execution. | Count, units and USD by band and side. For a price report use one counter denomination per distribution and name the weight used to rank bands. |
| Derived | Wallet contribution and concentration | Join both sides for every address i. Net USD = Bᵢ − Sᵢ. Net target units = units bought − units sold. Rank positive and negative net values separately. Top-1/top-5 net-buy share uses the sum of positive nets of eligible named addresses. Apply the same rule to absolute net sells. | USD, target units and %. Show buy, sell, net and data coverage. For explicit gross rankings use all priced USD on the requested side as denominator, including unattributed USD. |
| Derived | Wallet groups and follow-up | For buyer set A and seller set Z, form A−Z, Z−A and A∩Z. Count each address once and sum group buy/sell USD. With history, measure same-side return among current addresses or subsequent activity of a fixed earlier cohort. | Addresses, % of the stated cohort, buy and sell USD. Membership includes unpriced classified steps. |
| Derived | Venue, pair and pool contribution | For group g report B_g and S_g, B_g / B, S_g / S and B_g − S_g. Partition each axis independently, retaining unknown keys. | USD and % of the relevant side across the covered market. With a verified pool key, rank pools within the stated scope. |
| Derived | Optional interval change | For X in {B,S}, ΔX = X_target − X_reference. Growth = ΔX / X_reference. Buy-share change uses percentage points. For unequal durations compare USD/hour. | USD, %, percentage points or USD/hour. Address and band deltas use the same populations and cutoffs in both windows. |

> **Note** A covered empty side has zero volume. Steps with no usable price have unknown USD. Report priced steps / total steps and ambiguous directions. A zero denominator leaves a ratio undefined. USD, token quantity and address count can move differently. Buy-minus-sell USD describes executed legs. Holding periods, top-holder status and wallet balances require separate evidence.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:buy-sell-pressure-analysis/scripts/pressure.py` | Prepare the existing Bitquery fixed-pool aggregate and compute directional comparisons plus frequency/mean-size effects from that specific receipt. |

> **Note** For the fixed-pool calculator, pass `--prepare --scope <JSON>` via `run_python`. The scope contains `network`, `pool`, `token`, `counter_token`, verified `side`, and UTC pairs `reference` and `target`. Use `bitquery_pool_id` for a shared pool contract where needed, or `bitquery_network` for a verified network spelling outside the script's mapping. Check the usage-based cost and each time predicate before charging. Submit its prepared GraphQL with `presentation="saved"`, then run the same script with `result_id` and `--scope`. A failed call accepts `--error` with its actual reference. Calculate growth rates, the change in balance and any hourly rates from the side totals using the formulas above.

The current fixed-pool request restricts all four aggregates to the exact pair, pool and individual half-open intervals. It reads no history before, between or after them. Use a single aggregate request. Record independent counts, provider pair orientation and first and last observed trade times for each interval. Report changes only among the returned indexed observations. Matching counts do not prove uninterrupted indexing. An empty window, incomplete pricing, unidentified sides or inconsistent pair data cannot establish a full change. An earlier saved aggregate with separate index bounds remains usable for its original scope.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Buy/sell totals and trading cadence | Which side led, and was the activity sustained or concentrated in a few bursts? | Show buy and sell USD, target units, step counts, buy share and B − S. Split the requested window into equal UTC bins when timing matters. Compare with a reference only for change questions. | Distinguish repeated buy-leading bins from one large spike. For a share shift, give both sides’ absolute changes. |
| Execution size and price distribution | Did large or small executions dominate? At which executed prices did most units or dollars trade? | Use priced count × mean and fixed USD size bands by side. For price bands use the two decimal leg quantities per step, the same counter token and explicit band edges. | Give each band's counts and requested weight. A large swap alone cannot identify the owner's wealth. For changes, attribute the side USD change to count and mean size. |
| Venue and pair distribution | Which DEX, pair or pool accounted for buying or selling across the chain's covered pools? | Break down buy and sell USD independently by project or protocol family, counter-token identity, or verified pool ID. Keep unknowns and reconcile each axis to the same window totals. | Show whether opposing local balances offset across venues. Skip the venue split when one specified pool fixes the market. |



- Bitquery — `reference:buy-sell-pressure-analysis/references/window-bitquery.md`


For a two-period comparison load the selected aggregate example on demand.

- Bitquery — `reference:buy-sell-pressure-analysis/references/interval-bitquery.md`

## 4. Result Delivery

**Result.** Name the chain, target, venue scope, source and analyzed UTC window. Answer the requested question with buy and sell figures and the denominator or unit that supports the conclusion. For time bins, price bands, addresses or venues show the leading contributions and their coverage. For wallet flows, give gross buy, gross sell and signed net for each leader. Distinguish trade-window dates from the retrieval timestamp and report the latter only when recorded. For change or cohort follow-up give the extra window and its role. Report comparison deltas in dollars and share changes in percentage points.

**Rationale.** Cite the GraphQL receipt, the priced/total counts and any limits to period or market coverage. For Research machine-readable handoff preserve `analysis_scope`, `measurements`, `findings`, `evidence`, `coverage_and_limitations` and `investigation_leads`.

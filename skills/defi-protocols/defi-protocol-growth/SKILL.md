---
name: defi-protocol-growth
description: Explain trading growth or decline across sampled pools of a DeFi exchange.
  Separate changes in execution count from average trade size and test whether one
  pool dominated the move.
metadata:
  id: skill:defi-protocol-growth
  version: 1.1.0
  category: DeFi Protocols
---

# DeFi Protocol Growth

## 1. Definition

### Core Capability and Objective

Measure how trading volume changed across a fixed sample of one exchange's pools. Estimate how much of the move came from execution counts and how much came from changes in average trade size. Test the sensitivity of the result to the largest contributor.

### Applicability and Scope

Did turnover rise because the sampled pools processed more trades? Did one pool explain a majority of gross gains? Would a decline persist without the pool with the largest drop?

### Research Subject

Use one verified DEX ID and network. Confirm the protocol version and requested venue before interpreting results. A provider may assign separate IDs to different implementations. Keep them separate. Match pools by network and contract address.

### Input Parameters

Set the network, DEX ID, ranking duration, page and cutoff. Default to page 1 of the six-hour trending ranking and adjacent 30-minute windows. State the defaults. Use adjacent 15-minute windows for a timing check. A ranking period selects the pool sample.

### Capability Limits

The method measures execution activity in sampled pools. It cannot establish protocol-wide turnover, TVL, deposits, revenue or unique traders. A routed trade can produce several pool executions. Trending rankings can overweight recent activity. For historical TVL attribution, require separate disjoint balance histories.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:new_trending_pools:trending_pools` | Trending Pools by Network | Pool identities, DEX IDs, creation times, rolling USD volume and transaction counts | network, duration, page | One pool on a ranked page |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse an existing matched page. Before a new `query_data` REST read, check permission and cost. Use the confirmed network, duration and page, a unique request ID and saved presentation. Inspect the complete result with `read_result`. Stop on denial or unknown price. Avoid combining pages fetched at different times.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Pool and exchange | pools.address, resource_id and relationships.dex.data.id | Network, pool and version |
| Native | Activity | volume_usd and transactions for m15, m30 and h1 | USD, buys and sells |
| Derived | Adjacent windows | Earlier = h1 minus m30 and latest = m30. For 15 minutes use m30 minus m15 and m15 | Apply separately to USD, buys and sells |
| Derived | Execution count N | Sum buys and sells across matched pools | Pool executions per window |
| Derived | Average size S | Total traded USD divided by N | USD per execution |
| Derived | Count contribution | (N1 − N0) × S0 | USD at the earlier mean |
| Derived | Size and mix contribution | N1 × (S1 − S0) | USD at the latest count |
| Derived | Contributor share | Largest gain divided by gross gains for an increase, largest loss magnitude divided by gross losses for a decrease | Percent of movement in the same direction |

> **Note** Require common rolling cutoffs within a page. A receipt timestamp only dates retrieval. Reject inconsistent cumulative data, conflicting identities and duplicate pools. Exclude incomplete pools and those too young at retrieval. Report all exclusions and any uncertainty from source delays. Require at least two matched pools and an execution count above zero in both windows.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:defi-protocol-growth/scripts/analyze.py` | Attribute trading growth to counts and size, reconcile gross changes and remove each largest contributor in turn. |

> **Note** Pass the script ID as script_path to `run_python`, the saved page ID as result_id and options as strings in args. Use `--network NAME --dex ID --duration DURATION --as-of ISO_TIMESTAMP`. Add `--page NUMBER --minutes 15` when needed. Use a timezone-aware cutoff. For the CLI put the saved receipt path before the options. Check exit status and parse JSON from stdout. Indexes refer to zero-based rows of result.pools.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Explain the net move | Did more executions drive turnover? | Sum both contributions and reconcile to the USD change before rounding | The breakdown applies count first. The remaining component includes shifts among pools |
| Test concentration | Did a single pool dominate? | Compare the largest directional contribution with half of the gross amount in that direction | A strict majority indicates concentration. A flat total has no directional test |
| Remove the largest contributor | Would the direction survive? | Subtract that pool from both periods, testing ties separately | A reversal can occur below majority when opposite changes offset one another |
| Check timing | Is the move persistent? | Repeat on the shorter pair of windows and inspect exclusions | These windows overlap the original observations |

## 4. Result Delivery

**Result.** Report the change, execution counts, average sizes and USD contributions. Show gross gains and losses, the leading pool's share, the strict majority test and the change after exclusion. State the matched pool count and scope.

**Rationale.** Cite the dataset, receipt, network, DEX ID, page, ranking period and retrieval time. Give the source row indexes and pool addresses behind the leading changes. Keep the original row order for verification. Explain selection effects, the attribution order and any sensitivity to timing.

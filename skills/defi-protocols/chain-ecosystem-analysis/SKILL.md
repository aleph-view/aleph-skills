---
name: chain-ecosystem-analysis
description: Test whether a change in trading activity on one chain persists after
  removing the largest DEX from a fixed pool sample. Identify the venues that drove
  the change.
metadata:
  id: skill:chain-ecosystem-analysis
  version: 1.1.0
  category: DeFi Protocols
---

# Chain Ecosystem Analysis

## 1. Definition

### Core Capability and Objective

Measure how trading changed across decentralized exchanges on one network. Remove the earlier volume leader and compare the direction and size of the remaining move.

### Applicability and Scope

Did activity accelerate across the sampled venues or did the largest exchange explain the increase? Which venue offset a decline? Use one saved ranking page to hold the pool set fixed across adjacent windows.

### Research Subject

One network, a ranked page and an exchange ID for each pool address. Keep versions with different IDs separate. Preserve both underlying token addresses and the original row order.

### Input Parameters

Confirm the network, ranking duration, page and cutoff. Default to page 1 ranked over six hours and two 30-minute windows. Use 15-minute windows on request or for a sensitivity check. State any selected defaults. The ranking duration determines which pools are sampled.

### Capability Limits

Trending pages select pools using recent activity. A trade routed through multiple pools can generate several executions. Results describe traded dollars in the sample. They cannot establish unique users, chain-wide turnover, protocol TVL, fees, deposits or capital flows. A historical TVL question requires separate matched balance evidence.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:new_trending_pools:trending_pools` | Trending Pools by Network | Pool addresses, DEX IDs, creation times and rolling USD volume | network, duration, page | One pool on the requested page |

Use `search_datasets` and `load_resource` with the `data:` prefix. Prefer an existing matching receipt. Check permission and cost before a new `query_data` REST read. Use the chosen network, duration and page with a fresh request ID and saved presentation. Inspect the complete result with `read_result`. Do not combine separately refreshed pages. Stop at denial or unknown price.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Pool and venue | pools.address, resource_id and relationships.dex.data.id | Network, pool and DEX |
| Native | Rolling volume | volume_usd.m15, m30 and h1 | USD of executions over each trailing window |
| Derived | Adjacent intervals | Earlier 30 minutes = h1 minus m30. Latest 30 minutes = m30. For 15 minutes use m30 minus m15 and m15 | USD. Both observations must share a rolling cutoff |
| Derived | Venue change | Latest sum minus earlier sum across matched pools | USD. Divide by a positive earlier sum and multiply by 100 for percent |
| Derived | Exclusion test | Subtract the earlier leader’s amounts from both totals | Compare signs before and after exclusion. Test tied leaders separately |

> **Note** Stop on inconsistent cumulative volumes or conflicting identities. Exclude missing measurements and pools too young at retrieval to span both windows. Refresh delays can shorten observed coverage. Leave the exact window end unknown when only receipt time is available.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:chain-ecosystem-analysis/scripts/analyze.py` | Attribute two windows of trading to sampled venues and retest without the earlier leader. |

> **Note** Use `run_python` with the script ID as script_path, the saved page ID as result_id and options as strings in args. Supply `--network NAME --duration DURATION --as-of ISO_TIMESTAMP` and optionally `--page NUMBER --minutes 15`. Use a timezone-aware cutoff. The CLI takes the original receipt path before those options. Read JSON from stdout and check exit status. Indexes refer to zero-based rows in result.pools.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Attribute the change | Which venues drove the move? | Reconcile changes by DEX ID to the sample and compare shares in both windows | Rising share can accompany falling volume |
| Exclude the leader | Did the direction persist? | Remove the highest earlier volume from both periods and compare the residual change with zero | A flat residual eliminates the directional move. A zero starting balance leaves percentage growth undefined |
| Test sensitivity | Does the conclusion depend on timing? | Repeat with adjacent 15-minute windows and recheck pool coverage | Nested tests share observations. They cannot establish an independent trend |

## 4. Result Delivery

**Result.** Give the sample change and each exclusion result. Identify the largest supporting and opposing contributions. Report venue IDs, matched pools, missing observations and sensitivity to window length.

**Rationale.** Cite the dataset, receipt, retrieval time, network, ranking duration and page. Show the rolling fields, subtraction, denominators and excluded pool indexes. Keep full addresses and original order in the cited receipt. State selection bias and source clock uncertainty.

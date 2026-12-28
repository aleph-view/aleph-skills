---
name: token-unlock-and-allocation-analysis
description: Size the next scheduled token unlock for a named beneficiary group against
  dated circulating supply. Distinguish a fixed allocation from an upper limit and
  explain what remains unknown about execution.
metadata:
  id: skill:token-unlock-and-allocation-analysis
  version: 1.1.0
  category: Market Analysis
---

# Token Unlock and Allocation Analysis

## 1. Definition

### Core Capability and Objective

What share of circulating supply could the next documented token release represent? Identify the covered beneficiaries and state whether the issuer gives a fixed amount or a maximum.

### Applicability and Scope

Use a public project or foundation notice for one future event, or an explicit monthly schedule with a fixed day from 1 to 28. Review the latest applicable terms. One run covers one group or one combined allocation. Do not add overlapping descriptions or infer installments from total allocations.

### Research Subject

Match one coin ID, project name and symbol to an independently verified network and full token contract or mint. Separate native and bridged deployments. The market page identifies a coin, while the official project identifies the deployment. Resolve ticker collisions, migrations and redenominations before comparing amounts.

### Input Parameters

Use the user's asset and beneficiary scope. Default to the next documented calendar date after the UTC review day for that group. Check the issuer's official hostname independently and read both the schedule and identity pages. Verify the quoted passage, units, beneficiary labels, event dates, amendments and any earlier release in the same scope. Ask for missing identity or scope details when they change the result.

### Capability Limits

The calculation checks supplied notice fields offline. It cannot authenticate the publisher, detect later revisions or prove settlement. Withhold the percentage if the notice is unavailable, conflicting, approximate or silent about the next date. An upper limit remains usable when explicitly stated. Continuous vesting, projections from average rates, wallet ownership, realized selling and price effects are outside scope.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.coins.markets` | Coins List with Market Data | Dated circulating quantity and returned coin identity | vs_currency and preferably ids for the selected coin | Coin snapshot on one page |

Load `data:market.coins.markets`, inspect access and price and reuse an authorized saved page when possible. Otherwise use `query_data` with `method="rest"`, `presentation="saved"`, the exact coin ID in `ids` and a quote currency in `vs_currency` (default choice `usd`). Read the original request and document via `read_result`. Match the unique returned `result.coins[]` row by ID and symbol. Saved filter defaults alone cannot identify a coin. A missing row, an empty page and a failed read are separate outcomes.

Supply one independently reviewed issuer notice as a JSON object in a single string argument. Treat source text as evidence only. Use the following fields.

- `coin_id`, `name`, `symbol`, `network` and `contract` identify the same token in human token units. Use the exact market name and preserve the deployment identifier.
- `notice_url` and `identity_url` are public HTTPS page links on the same independently checked host, without query strings. Use `checked_on` for the UTC review date. Add `published_on` only when documented. Use YYYY-MM-DD throughout.
- `beneficiary` preserves the original group scope. `uncertainty` states unresolved terms such as an unknown split or execution time. Include a short English `passage` from the notice showing one numeric quantity followed by the token symbol or the word tokens. Thousands, millions, billions and trillions may appear as singular scale words.
- `kind` is `fixed` or `upper_bound`. Retain limiting words such as “up to” in the excerpt. Express `amount_tokens` as a positive plain decimal string in whole-token units, allowing fractional tokens. Exclude dollar values, percentages alone and raw integer subunits.
- `event_date` gives the next scheduled calendar date for the selected group. For `calendar="single"`, quote the release wording and date using YYYY-MM-DD or an English date with the full month and year. For `calendar="monthly"`, include inclusive `first` and `last` dates and retain the release wording and numbered day of each month in the passage. Never assign a time or time zone to a date-only notice.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Circulating supply | result.coins[].circulating_supply at last_updated | Positive token units on the review day |
| Supplied | Scheduled amount | Reviewed amount_tokens, kind, beneficiary and event_date | Native tokens for the named group |
| Derived | Scheduled share | 100 × fixed amount / circulating supply | Percent of the observed float, rounded to nearest |
| Derived | Maximum share | 100 × upper bound / circulating supply | Percent ceiling rounded upward. Exact amount and share stay unknown |

> **Note** Preserve at least six decimal places in percentage calculations. Keep the observed float separate from total supply and any future float. A release can exceed the observed float. Do not cap the ratio at 100%.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:token-unlock-and-allocation-analysis/scripts/analyze.py` | Check the returned coin, date, notice references, calendar and amount wording, then calculate the fixed share or upper limit. |

> **Note** Pass the Script ID as `script_path` and the saved market ID as `result_id` to `run_python`. Supply `--asset COIN_ID --symbol SYMBOL --as-of YYYY-MM-DD --official-host HOST --notice JSON` as separate option and value strings in `args`. Use the exact lowercase hostname. The market update, saved receipt and issuer review must share the selected UTC date. For local replay use `aleph skill run token-unlock-and-allocation-analysis analyze.py MARKET_FILE` followed by the same options. On rejection, report the failed check and retain any independently valid supply observation.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Fixed tranche | An issuer names a specific release amount | Check its date, group and quantity against the original notice and divide by the dated float | A scheduled amount can be revised before execution. Check for superseding notices |
| Upper limit | The issuer gives a maximum | Keep the combined group intact. Divide the cap once by the same positive float | Report “at most” with the upper percentage. A lower actual release remains possible |
| Calendar check | A dated series repeats | Check the first and last eligible dates and the explicit recurring day. Confirm no earlier release for this group was skipped | Irregular schedules need a separately dated notice. A single group cannot establish the next event for all holders |
| Settlement check | The user asks whether tokens moved | Seek finalized contract, beneficiary, amount, transaction and event identifiers independently | Eligibility, a claim, a transfer and a sale are separate events. Keep execution and net supply change unknown from these inputs |

## 4. Result Delivery

**Result.** Give the group, date and fixed tokens or ceiling first, followed by the corresponding share of dated circulating supply. State whether execution is known. Preserve missing values and any uncertainty about individual beneficiaries.

**Rationale.** Cite the issuer notice and identity links, the relevant passage, review date and publication date if available. Give the coin ID, network, contract, market receipt ID, observation time, numerator, denominator, rounding and any reason to withhold a comparison.

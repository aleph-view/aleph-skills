---
name: venture-funding-and-investor-activity
description: Review the listed projects in a venture investor category. Compare their
  market capitalizations and distinguish confirmed financing rounds from incubation,
  token purchases and other backing in primary disclosures.
metadata:
  id: skill:venture-funding-and-investor-activity
  version: 1.1.0
  category: Institutional Capital
---

# Venture Funding and Investor Activity

## 1. Definition

### Core Capability and Objective

Which projects feature in an investor portfolio category, and which have explicit evidence of participation in a named financing round? Measure how much of the displayed projects' combined token capitalization those links represent.

### Applicability and Scope

Start with the displayed leads on one investor category page. Match every lead to a dated USD market observation. For participation questions, separately verify first-party disclosures by the named investor or issuer. Use the report date as the disclosure clock.

### Research Subject

One investor label, category ID, listed coin IDs and their associated projects. Distinguish a company, its chain and its token. Establish each relationship independently. A historical brand change may link two published names without establishing the same legal fund vehicle.

### Input Parameters

Choose a portfolio category by exact ID and displayed name, a UTC cutoff and the permitted separation between observations. Allow 30 minutes by default for two neighboring snapshots. Shorten the tolerance in a fast market or widen it only with a stated rationale. Confirm ambiguous investor aliases, token mappings and investment types before classifying a disclosure.

### Capability Limits

The page displays up to three leads. It cannot establish current holdings, investment weights, cash deployed, amounts attributable to one backer or a complete count of financing rounds. This method cannot recover a historical quarter from a current screen. For a period-wide census obtain a complete dated disclosure universe separately.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.categories.markets` | Coins Categories List with Market Data | Exact investor category, update time and displayed token leads | view | One category per row |
| `market.coins.markets` | Coins List with Market Data | Match each unique coin ID to its USD capitalization and time | vs_currency, ids, page, per_page | One listed coin per row |

Use `search_datasets` and `load_resource` with the `data:` prefix. Reuse matching saved results. Check access and cost before any new read. For each approved `query_data` REST request supply a fresh request UUID and saved presentation. For discovery select `{"view":"volume_top100"}`. Select USD markets for the exact comma-separated lead IDs or use an existing USD page containing every lead. Verify actual output IDs and the original request if saved parameters contain default filters. Follow `read_result` cursors. Stop on denial, incomplete evidence or an unknown price.

Verify informational notices on independently established official hosts. Preserve the publication date, issuer, named investor, project linkage, specific passage, relevant corrections and disclosed action. Confirm a common category across any rebrand. Exclude partners or similarly named funds without evidence. A strategic purchase of tokens, graduation from an accelerator or a generic statement of support alone cannot establish a named financing round.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Displayed leads | categories.id, name, updated_at and top_3_coins_id | Unique coin IDs at the portfolio observation |
| Native | Capitalization | coins.id, market_cap and last_updated | USD and UTC per lead |
| Derived | Sample share | 100 times each lead's cap divided by the sum across all displayed leads | Percent of the dated sample |
| Derived | Disclosure coverage | 100 times the sum of unique matched lead caps divided by the sample total | Percent with a reviewed backing link or explicit financing round |
| Derived | Named rounds | Distinct reviewed issuer and event ID pairs explicitly identified as financing rounds | Count within supplied evidence only, independent of repeated reports |

> **Note** A missing or nonpositive capitalization prevents the comparison. Record unmatched leads and leave unsupported coverage unknown. A documented round covering a company does not imply that the investor owns its token.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:venture-funding-and-investor-activity/scripts/analyze.py` | Reconcile category leads and market values, collapse repeated disclosures and calculate sample coverage. |

> **Note** Use `run_python` with the script path, category receipt as `result_id`, saved presentation and arguments `--markets RESULT_ID --category CATEGORY_ID --name EXACT_NAME --as-of UTC_TIMESTAMP`. Optionally set `--max-skew-seconds` from 0 to 86400. In the CLI pass the category file first and keep both original receipt filenames together. Read JSON from `result.stdout`.

For a disclosure review repeat `--investor LABEL` for each verified name shown in the portfolio title and `--host HOST` for each official hostname. Add one `--disclosure JSON` per primary report. Use exactly the fields `category`, `coin`, `investor`, `issuer`, `event`, `kind`, `url`, `date` and `section`. Use lowercase hyphenated issuer and event IDs consistently across copies. Classify as `financing_round`, `incubation`, `token_investment` or `other_backing`. Provide a clean HTTPS information page, its displayed YYYY-MM-DD date before the cutoff day and a section reference. The script checks supplied labels and dates. It cannot authenticate a website, parse a disclosure or resolve aliases on its own.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Screen | Which projects appear on the page? | Reconcile all coin IDs and check the maximum timestamp separation | The sample describes listed projects only |
| Classify | Which actions qualify as financing? | Verify the exact issuer, investor, round and original passage. Keep one matching action per issuer and event | A repeated announcement does not count again. Withhold conflicting records until resolved |
| Compare | How much of the sample has explicit evidence? | Compare matched capitalization with the full displayed sum. Count each project once even with multiple rounds | Large projects can dominate the share. Report the count and each underlying weight as well |

## 4. Result Delivery

**Result.** Give the displayed leads, capitalizations and shares. Separate financing rounds, other forms of backing and unresolved links. State the number of reviewed records and the period the evidence can support.

**Rationale.** Cite both saved IDs, coin IDs, UTC clocks, timing tolerance, numerator and denominator. For each classification preserve the primary reference, date, investor name and justification. Explain duplicate handling, omitted records and why the result cannot determine the investor's exposure.

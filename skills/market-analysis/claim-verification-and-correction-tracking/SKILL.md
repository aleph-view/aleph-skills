---
name: claim-verification-and-correction-tracking
description: Trace a single public claim to its issuer, linked amendments, withdrawals
  and independent counterevidence. Distinguish corrections from repetition.
metadata:
  id: skill:claim-verification-and-correction-tracking
  version: 1.0.0
  category: Market Analysis
---

# Claim Verification and Correction Tracking

## 1. Definition

### Core Capability and Objective

Did the original publisher correct or withdraw this specific claim?

Trace a single public claim to its issuer, linked amendments, withdrawals and independent counterevidence. Distinguish corrections from repetition.

### Applicability and Scope

Which reports independently challenge the claim and which only repeat it? Repeated coverage by the same origin does not establish corroboration.

### Research Subject

One atomic claim and its exact publisher versions. A reprint of the same origin adds no independent support.

### Input Parameters

Supply `claim, issuer, domain, records` in evidence order. Each record has `id, claim, origin, url, value, known_by, kind`. Use the original issuer name as origin on primary records. The known_by field is a latest-known bound, independent of any unknown edit time. Give `published_at` for the first assert and whenever known. Add `edited_at` only when documented. For correct or withdraw require `replaces, old_value, explicit=true` and a changed value or withdrawal marker. For confirm, contradict or copy identify the cited version with `about`. Normalize equivalent wording and values before comparison.

Use `--case` with a single JSON object and `--as-of` with an explicit time zone. All dates require ISO 8601 offsets unless specified as Unix seconds. Resolve ambiguous identities before retrieval. Keep the smallest supported observation set. The calculator checks structure and consistency. Verify source content separately.

For a launch rescheduled from 16:00 to 18:00 and then to 19:00 in the same time zone, link each revision to its immediate predecessor. Preserve when each version was observed. Leave undocumented edit times unknown. A stale page seen later is a copy of the earlier version. Set `kind=copy` and point `about` to that version so it cannot supersede a correction. Track a revised chart reference price as a separate claim. Neither the schedule nor the reference price proves a trade occurred.

### Capability Limits

The result describes the publisher record. An incomplete archive cannot establish falsity, actual execution or a precise edit time. Review source authenticity and independence outside the calculator.

## 2. Data & Metrics

### Data Sources

| Evidence | Field group | Meaning | Required inputs | Grain |
|---|---|---|---|---|
| Supplied | Original | Publisher's statement | Issuer, exact claim, URL and clocks | One version |
| Supplied | Correction | Dated amendment or explicit withdrawal | New value and earlier version | One linked change |
| Supplied | Other evidence | Confirmation, contradiction or copy | Origin and exact target | One source per version |

Start with the primary page and its preserved earlier wording. Keep explicit revision links and independent challenges, including unresolved contradictions. Supply the root issuer domain and reviewed original reporting organization for every external source. Record copies as such. Do not infer a correction from disappearance or from a different publication alone. No live feed is required.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Version facts | records[].value, records[].origin, records[].published_at and records[].known_by | One dated assertion and observation bound |
| Derived | Publisher outcome | Last linked primary kind after matching replaces and old_value | Corrected, withdrawn or no correction observed |

> **Note** Missing evidence stays unknown. Preserve original precision and the full identifier for each observation. Round only in the narrative.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:claim-verification-and-correction-tracking/scripts/analyze.py` | Trace a single public claim to its issuer, linked amendments, withdrawals and independent counterevidence. |

> **Note** Use `run_python` with the script ID as `script_path`. Omit `result_id`. For the CLI use `aleph skill run claim-verification-and-correction-tracking analyze.py` followed by the same arguments. Append `--case JSON --as-of ISO_UTC` as four separate arguments. Read JSON stdout. Exit 2 withholds a conclusion and gives the reason.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Version audit | Did the original publisher correct or withdraw this specific claim? | Compare explicit old and new values from the same issuer | Separate a correction from an unannounced apparent difference |
| Source review | Which reports independently challenge the claim and which only repeat it? | Group by cited version and reporting origin before counting challenges | Repeated coverage by the same origin does not establish corroboration |

## 4. Result Delivery

**Result.** Quote the precise original and latest positions with links, counterevidence and excluded copies. State whether the event itself was independently established.

**Rationale.** Repeated coverage by the same origin does not establish corroboration. Include the cutoff, observation times, evidence IDs or primary URLs, units, exclusions and unresolved assumptions. Keep the ordered inputs and the complete calculation available for review.

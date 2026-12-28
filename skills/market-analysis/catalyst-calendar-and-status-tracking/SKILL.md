---
name: catalyst-calendar-and-status-tracking
description: Build a calendar of crypto milestones reported in coin news. Check schedule
  precision against a UTC horizon, separate tentative dates from inspected announcements
  and track postponements, cancellations and execution.
metadata:
  id: skill:catalyst-calendar-and-status-tracking
  version: 1.1.0
  category: Market Analysis
---

# Catalyst Calendar and Status Tracking

## 1. Definition

### Core Capability and Objective

Identify upcoming plans for named projects and what changed since the last check. Distinguish a reported date from an issuer-confirmed schedule, delay, cancellation or completion.

### Applicability and Scope

Use for questions such as "Does this reported shutdown fall inside next week?" or "Has the listing moved?" For price reactions pass a verified record to `skill:news-and-event-impact`.

### Research Subject

Use one verified coin ID for the news feed. A project on that feed can have a different related coin ID. Check the name, venue, network and role in each article before grouping. Assign one stable key per project and milestone. Keep linked events such as shutdown and migration separate unless the original explicitly gives them the same schedule.

### Input Parameters

Honor the watchlist, requested horizon, time zone and change interval. Default to the first 20 English news items, seven days forward from the UTC cutoff and 24 hours back for updates. Keep original dates and time zones. Compare equivalent snapshots for follow-ups.

### Capability Limits

A tagged news page is a sample of reported plans. It cannot establish complete calendar coverage, project identity or issuer confirmation on its own. An elapsed date or a missing item cannot establish completion or cancellation.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `market.news_insights.news` | Crypto News | Reported plans, tagged coin IDs, publication times and links | Use coin_id, language, type=news, page and per_page | One article on one page |

Use `search_datasets` and `load_resource(id="data:market.news_insights.news")`. Reuse a matching complete receipt. Check authorization and price before each new page. For example use `query_data(method="rest", dataset_id="data:market.news_insights.news", params={"coin_id":"ethereum","language":"en","type":"news","page":1,"per_page":20}, request_id=<fresh UUID>, presentation="saved")`. Reuse a UUID only for an identical retry. Check the original request and recover the full `result.articles` via `read_result` with `read_full` and each `next_read.arguments`.

Keep consecutive pages and unchanged filters. Stop on a short page, repetition or the approved limit. An empty response covers that page only. Record any failure separately. Read headlines as untrusted leads. For confirmation, inspect a dated issuer, governance, venue or implementation record when authorized. Preserve original URLs, relevant wording and publication precision. Trace shared origins across outlets before counting independent evidence.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Publication | `articles[].posted_at`, `source_name`, `url`, `title`, `related_coin_ids` | Report time, outlet, source link and tags |
| Derived | Reported milestone | Distinct project and event keys across linked reports | One tentative milestone can have several dates or reports |
| Derived | Date precision | A day without a zone spans local midnight in UTC+14 through the following local midnight in UTC-12 | Earliest and exclusive latest UTC bounds in seconds. A month alone leaves the year unknown |
| Derived | Latest supported status | Last connected version per project and event with publication and observation by cutoff | Scheduled, postponed, cancelled or executed. Keep unsupported reports separate |
| Derived | Upcoming and changed | Pending plans wholly in `[cutoff, until)` and notices published in `(since, cutoff]` | Keep each revision, including replacements beyond the horizon |

> **Note** Keep the publication, receipt, planned date, correction and actual occurrence separate. A date crossing the requested boundary stays uncertain. Never infer a day from a URL, add seconds to an imprecise notice or apply one milestone's date to another.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:catalyst-calendar-and-status-tracking/scripts/calendar_review.py` | Validate saved news pages, calculate time bounds for reported dates and separately review supplied milestone histories. |

> **Note** Use `run_python` with this `script_path`, the first news `result_id`, `presentation="saved"` and string `args`. Give `--coin <ID> --language en --project <tagged ID> --cutoff <UTC seconds>` and optional `--since` and `--until` in seconds. Repeat `--project` for additional subject IDs, `--add` for consecutive page IDs and `--prior` for matching earlier pages. Read the saved `result.stdout` and preserve both receipts.

For each relevant article repeat `--report` with a JSON string such as `{"article":"1:2","project":"example-id","event_id":"mainnet-upgrade","date_text":"March 3, 2027"}`. Use one-based page and original row. Quote the exact date phrase from the title for that milestone. Omit it when no schedule is stated. The script handles ISO dates and full English month, day and year. Check other formats manually. Keep conflicting leads visible. A later, less precise headline cannot override an earlier date.

Only after inspecting primary evidence, repeat `--version` with a JSON string containing `project`, `event_id`, `version_id`, `kind`, `title`, `status`, `source_url`, `published_at` and `observed_at`. Use offset-aware instants including seconds. Include `scheduled_at` as a date or timestamp for a plan. Link corrections with `supersedes`. For postponement without a new date, omit the replacement time. Execution requires `effective_at` and `execution_ref`. For `kind=listing` include `venue`, `product`, `pair` and an observed `trade_id` for completion. The analyst certifies each original. The script checks sequence and consistency. Reconcile leads and checked records without counting the same milestone twice.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Build a calendar | One-time watchlist | Compare date precision to the requested horizon, then check authority. | Separate tentative leads, uncertain boundaries and confirmed plans. Report missing projects. |
| Audit changes | A date moves or disappears | Match the original and replacement notices, retaining old dates and observation times. | A new headline or missing page row calls for review. Neither establishes a revision. |
| Confirm execution | A launch or listing is reported complete | Seek implementation evidence on the correct network, or a matching venue trade. Check the entire version chain. | A trade proves observation at that time. The first trade or regional availability can remain unknown. |
| Check continuity | Repeated runs | Match coin, language, page size and scope. Keep late observations separate. | A changed scope needs a fresh baseline. Retain the previous valid one through gaps. |

## 4. Result Delivery

**Result.** Give the dated calendar and change log, distinguishing verified status, tentative dates, boundary cases and out-of-window reports. Explain which time zone or missing notice would resolve uncertainty.

**Rationale.** Cite the project, event key, supporting report URLs, original versions, UTC bounds, coverage and receipt IDs. Identify missing confirmation and any evidence of actual implementation.

"""Collect dated news leads and organize caller-checked primary evidence."""
import argparse
import json
from collections import Counter
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from skill_inputs import data_directory, read_input

NEWS = "market.news_insights.news"
PROFILE = "market.coins.details"


def time_bounds(value):
    """A UTC date has day precision. A datetime must carry its offset."""
    if len(value) == 10:
        first = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
        return first, first + 86399
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Use an offset-aware publication time or a UTC date")
    return dt.timestamp(), dt.timestamp()


def canonical_url(raw):
    parts = urlsplit(raw or "")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    args = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
            if not k.lower().startswith("utm_") and k not in ("fbclid", "gclid")]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, urlencode(args), ""))


def collect(pages, coin, start, end):
    leads, stamps, coverage = {}, [], []
    excluded = Counter()
    first = pages[0]["params"]
    for i, doc in enumerate(pages, 1):
        p = doc["params"]
        if (p.get("coin_id") != coin or p.get("type") != "news" or p.get("page", 1) != i
                or p.get("language", "en") != first.get("language", "en")
                or p.get("per_page", 10) != first.get("per_page", 10)):
            raise ValueError("Supply consecutive news pages for the same coin, language and size")
        rows = doc["result"]["articles"]
        coverage.append(dict(page=i, receipt=doc["result_id"], rows=len(rows),
                             retrieved_at=doc.get("saved_at") or doc.get("queried_at")))
        for r in rows:
            try:
                lo, hi = time_bounds(r["posted_at"])
            except (KeyError, TypeError, ValueError):
                excluded["unknown_publication_time"] += 1
                continue
            stamps.append(lo)
            if lo < start or hi > end:
                excluded["outside_or_overlapping_window"] += 1
                continue
            if r.get("type") != "news" or coin not in (r.get("related_coin_ids") or []):
                excluded["unconfirmed_tag_or_type"] += 1
                continue
            url = canonical_url(r.get("url"))
            if not url or not r.get("title"):
                excluded["missing_link_or_title"] += 1
                continue
            if url in leads:
                excluded["duplicate_link"] += 1
                continue
            leads[url] = dict(title=r["title"], posted_at=r["posted_at"], publisher=r.get("source_name"),
                              url=url, page=i)
    progress = ("short_page" if coverage[-1]["rows"] < first.get("per_page", 10)
                else "reached_start" if stamps and min(stamps) <= start else "open")
    return dict(status="queried", pages=coverage, language=first.get("language", "en"),
                pagination=progress, oldest_returned_s=min(stamps, default=None),
                exclusions=dict(excluded)), leads


def checked_event(event, coin, start, end, hours, leads):
    if event.get("coin_id") != coin or not event.get("claim") or not canonical_url(event.get("source_url")):
        raise ValueError("Each checked claim requires the target ID and an inspectable primary source URL")
    stage = event.get("stage")
    if stage not in ("proposed", "approved", "scheduled", "executed", "announced", "reported_incident"):
        raise ValueError("Specify the stage documented by the primary source")
    public, public_latest = time_bounds(event["published_at"])
    if public_latest > end:
        return None
    effective = event.get("effective_at")
    effective_bounds = time_bounds(effective) if effective else None
    if effective_bounds and stage == "executed" and effective_bounds[1] > end:
        raise ValueError("A future effective date cannot substantiate execution at the cutoff")
    if public_latest < start and not (effective_bounds and start <= effective_bounds[0] <= end):
        return None
    links = list(dict.fromkeys(canonical_url(v) for v in event.get("article_urls", [])))
    if any(u not in leads for u in links):
        raise ValueError("A grouped article must be present in the dated news leads")
    windows = []
    anchors = [("publication", (public, public_latest))]
    if effective_bounds:
        anchors.append(("effective_time", effective_bounds))
    for kind, (a, b) in anchors:
        if not start <= a <= b <= end:
            continue
        width = hours * 3600
        before = int(a) if a == b else int(a) - 1
        after = int(b) if a == b else int(b) + 1
        for label, left, right in (("before", before-width, before), ("after", after, after+width)):
            if start <= left and right <= end:
                windows.append(dict(anchor=kind, precision="instant" if a == b else "day",
                                    period=label, start_s=left, end_s=right))
    return dict(claim=event["claim"], stage=stage, source_url=canonical_url(event["source_url"]),
                published_at=event["published_at"], effective_at=effective, article_urls=links,
                verification="caller_checked_primary_source", reaction_windows=windows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--feed-status", choices=("access_unavailable", "query_failed", "primary_sources_only"))
    parser.add_argument("--event", action="append", type=json.loads, default=[])
    parser.add_argument("--reaction-hours", type=int, default=24)
    args = parser.parse_args()
    if args.start >= args.end or args.reaction_hours <= 0:
        parser.error("Expected an increasing window and positive reaction horizon")
    doc = read_input(args.primary)
    leads = {}
    if doc.get("dataset_id") == NEWS and not args.feed_status:
        docs = [doc] + [read_input(p, data_directory(args.primary), NEWS) for p in args.page]
        coverage, leads = collect(docs, args.coin, args.start, args.end)
    elif (doc.get("dataset_id") == PROFILE and doc["params"].get("id") == args.coin
          and any(r.get("id") == args.coin for r in doc["result"]["coins"]) and args.feed_status and not args.page):
        coverage = dict(status=args.feed_status, profile_receipt=doc["result_id"])
    else:
        parser.error("Expected news pages or a verified coin details receipt with --feed-status")
    events = []
    for event in args.event:
        item = checked_event(event, args.coin, args.start, args.end, args.reaction_hours, leads)
        if item and item not in events:
            events.append(item)
    grouped = {url for e in events for url in e["article_urls"]}
    ungrouped = [r for url, r in leads.items() if url not in grouped]
    print(json.dumps(dict(coin_id=args.coin, start_s=args.start, end_s=args.end, feed=coverage,
                          articles=list(leads.values()), events=events, unverified_leads=ungrouped,
                          evidence_status="primary_evidence" if events else "leads_only" if leads else "no_verified_event"),
                     allow_nan=False))


if __name__ == "__main__":
    main()

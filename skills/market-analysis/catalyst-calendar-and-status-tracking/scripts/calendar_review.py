"""Keep project calendar leads separate from versioned, caller-verified milestones."""
import argparse
import json
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit
from news_pages import NEWS, compare, link, pages

from skill_inputs import data_directory, read_input

DAY = 86400


def instant(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?[0-5]\d)", value):
        raise ValueError("Use a time with seconds or retain a qualitative record at its source precision")
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Use an instant with a UTC offset")
    return dt.timestamp()


def proximity(value, start, end):
    if not value:
        return "unknown"
    if len(value) == 10:
        day = date.fromisoformat(value)
        # Without the source zone, UTC+14 through UTC-12 are possible.
        midnight = datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp()
        first, last = midnight - 14 * 3600, midnight + DAY + 12 * 3600
        if last <= start or end <= first:
            return "outside"
        return "inside_date_only" if first >= start and last <= end else "boundary_uncertain"
    return "inside" if start <= instant(value) < end else "outside"


MONTHS = ("January February March April May June July August September October November December").split()


def reported_date(title, text):
    """Parse only a supplied, verbatim schedule phrase. Never borrow a year from another report."""
    if text is None:
        return None, "unspecified"
    if not isinstance(text, str) or not text.strip() or not re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", title):
        raise ValueError("Quote the exact schedule phrase in the report title")
    if text in MONTHS:
        return None, "month_without_year"
    match = re.fullmatch(r"([A-Z][a-z]+) (\d{1,2}), (\d{4})", text)
    if match and match[1] in MONTHS:
        return date(int(match[3]), MONTHS.index(match[1]) + 1, int(match[2])).isoformat(), "day"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return date.fromisoformat(text).isoformat(), "day"
    return None, "other_precision"


def reported_plans(articles, reports, projects, cutoff, until):
    leads, seen = [], set()
    for report in reports:
        ref = report["article"]
        project, event = report["project"], report["event_id"]
        key = project, event, ref
        if (ref not in articles or project not in projects or not event.strip() or key in seen
                or set(report) - {"article", "project", "event_id", "date_text"}):
            raise ValueError("Supply a unique eligible report, project and event")
        row = articles[ref]
        meta = row["metadata"]
        if project not in meta["related_coin_ids"]:
            raise ValueError("Reported project must be tagged on the selected article")
        text = report.get("date_text")
        when, precision = reported_date(meta["title"], text)
        bounds = None
        if when:
            midnight = datetime.fromisoformat(when).replace(tzinfo=timezone.utc).timestamp()
            bounds = [midnight - 14 * 3600, midnight + DAY + 12 * 3600]
        leads.append(dict(article=ref, project=project, event_id=event, title=meta["title"],
                          published_at=meta["posted_at"], source=meta["source"], url=row["original_url"],
                          receipt=row["receipt"], comparison=row["comparison"], date_text=text,
                          date=when, precision=precision, possible_utc_s=bounds, status="unconfirmed",
                          window=proximity(when, cutoff, until)))
        seen.add(key)
    return sorted(leads, key=lambda row: instant(row["published_at"]))


def ledger(versions, projects, cutoff):
    histories = {}
    for item in sorted(versions, key=lambda v: instant(v["published_at"])):
        public = instant(item["published_at"])
        checked = instant(item["observed_at"])
        if max(public, checked) > cutoff:
            continue
        item = dict(item, kind=item["kind"].strip().casefold())
        url = urlsplit(item["source_url"])
        if (item["project"] not in projects or not item["event_id"] or not item["version_id"]
                or not item["kind"] or not item["title"] or url.scheme not in ("http", "https")
                or not url.hostname or url.username is not None or checked < public):
            raise ValueError("Require a matching, dated and inspected original record")
        key = item["project"], item["event_id"]
        trail = histories.setdefault(key, [])
        previous = trail[-1] if trail else None
        if (item.get("supersedes") != (previous and previous["version_id"])
                or any(x["version_id"] == item["version_id"] for x in trail)
                or previous and (instant(previous["published_at"]) >= public or previous["kind"] != item["kind"])):
            raise ValueError("Resolve ambiguous, disconnected or duplicate revisions")
        state = item["status"]
        if state not in {"scheduled", "postponed", "cancelled", "executed"}:
            raise ValueError("Unverified states stay in the lead list")
        if state == "scheduled" and not item.get("scheduled_at"):
            raise ValueError("Supply the stated date or offset-aware schedule")
        if item.get("scheduled_at"):
            proximity(item["scheduled_at"], cutoff, cutoff + DAY)
        if item["kind"] == "listing":
            for field in ("venue", "product", "pair"):
                values = {str(row.get(field) or "").strip().casefold() for row in [*trail, item]}
                if len(values - {""}) > 1:
                    raise ValueError("Reconcile the listing instrument or link a distinct event")
        if state == "executed":
            if not str(item.get("execution_ref") or "").strip() or not item.get("effective_at"):
                raise ValueError("Require a nonblank execution reference and an effective time")
            if instant(item["effective_at"]) > public:
                raise ValueError("A completion record cannot predate execution")
            if item["kind"] == "listing" and not all(str(item.get(k) or "").strip()
                                                      for k in ("venue", "product", "pair", "trade_id")):
                raise ValueError("Require an observed trade in the specified instrument")
        elif item.get("effective_at") or item.get("execution_ref"):
            raise ValueError("A plan has no proven execution time")
        trail.append(item)
    return histories


def schedule(history):
    current = history[-1]
    when = current.get("scheduled_at")
    if current["status"] != "postponed" or not when:
        return when
    old = next((v["scheduled_at"] for v in reversed(history[:-1]) if v.get("scheduled_at")), None)
    if not old:
        return when
    if len(old) == 10 or len(when) == 10:
        return when if when[:10] > old[:10] else None
    return when if instant(when) > instant(old) else None


def calendar(docs, projects, cutoff, until, versions=(), prior=(), since=None, *,
             coin, language="en", reports=()):
    if (not projects or any(not p.strip() for p in projects)
            or not 0 < cutoff < until or since is not None and since >= cutoff):
        raise ValueError("Require an explicit project set and positive windows")
    now = pages(docs, coin, language, cutoff)
    old = pages(prior, coin, language, cutoff) if prior else None
    compare(now, old)
    articles = now["articles"]
    leads = reported_plans(articles, reports, projects, cutoff, until)
    article_urls = {item["metadata"]["url"] for item in articles.values()}
    if any(not link(v["source_url"]) or link(v["source_url"]) in article_urls for v in versions):
        raise ValueError("Use a separately inspected original as status evidence")
    histories = ledger(versions, projects, cutoff)
    review, changes = [], []
    since = cutoff - DAY if since is None else since
    for key, history in sorted(histories.items()):
        current = history[-1]
        slot = proximity(schedule(history), cutoff, until)
        review.append(dict(current=current, history=history[:-1], window=slot,
                           upcoming=slot.startswith("inside") and current["status"] in {"scheduled", "postponed"}))
        for item in history:
            if since < instant(item["published_at"]) <= cutoff:
                changes.append(item)
    upcoming = sorted((row["current"] for row in review if row["upcoming"]),
                      key=lambda item: (len(item["scheduled_at"]) == 10,
                                        item["scheduled_at"] if len(item["scheduled_at"]) == 10
                                        else instant(item["scheduled_at"])))
    return dict(start_s=cutoff, until_s=until, changes_since_s=since, leads=leads, upcoming=upcoming,
                reviewed=review, published_updates=sorted(changes, key=lambda x: instant(x["published_at"])),
                coin_id=coin, language=language, coverage=now["coverage"], pagination=now["pagination"],
                excluded=now["excluded"], duplicate_links=now["duplicate_links"],
                missing_projects=sorted(projects - {item["project"] for item in leads}),
                reported_events=len({(item["project"], item["event_id"]) for item in leads}),
                retain_as_baseline=now["retain_as_baseline"], previous_coverage=now["baseline_coverage"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary")
    p.add_argument("--coin", required=True)
    p.add_argument("--language", default="en")
    p.add_argument("--report", type=json.loads, action="append", default=[])
    p.add_argument("--cutoff", type=int, required=True)
    p.add_argument("--until", type=int)
    p.add_argument("--since", type=int)
    p.add_argument("--project", action="append", required=True)
    p.add_argument("--version", type=json.loads, action="append", default=[])
    for name in ("add", "prior"):
        p.add_argument("--" + name, action="append", default=[])
    args = p.parse_args()
    root = data_directory(args.primary)
    docs = [read_input(args.primary, dataset=NEWS)] + [read_input(v, root, NEWS) for v in args.add]
    previous = [read_input(v, root, NEWS) for v in args.prior]
    report = calendar(docs, set(args.project), args.cutoff,
                      args.until if args.until is not None else args.cutoff + 7 * DAY,
                      args.version, previous, args.since, coin=args.coin, language=args.language, reports=args.report)
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()

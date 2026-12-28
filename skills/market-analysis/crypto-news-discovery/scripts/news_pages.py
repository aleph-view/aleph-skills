"""Validate complete, saved pages for one coin. A page is a mutable sample."""
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

NEWS = "market.news_insights.news"


def link(value):
    try:
        p = urlsplit(value or "")
        if p.scheme not in {"http", "https"} or not p.hostname or p.username is not None:
            return None
        if any(c.isspace() or ord(c) < 32 for c in value) or p.port == 0:
            return None
    except (TypeError, ValueError, AttributeError):
        return None
    params = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
              if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path, urlencode(params), p.fragment))


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Missing timestamp")
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise ValueError("Time needs a UTC offset")
    return dt.timestamp()


def pages(docs, coin, language, cutoff=None, start=None):
    articles, seen, coverage, excluded, duplicates = {}, {}, [], [], []
    size = docs[0]["params"].get("per_page", 10)
    if not coin.strip() or not language.strip() or type(size) is not int or not 1 <= size <= 20:
        raise ValueError("Supply coin, language and a valid page size")
    if not 1 <= len(docs) <= 20:
        raise ValueError("Use one to twenty pages")
    for number, doc in enumerate(docs, 1):
        p = doc["params"]
        rows = doc["result"]["articles"]
        observed = timestamp(doc.get("saved_at"))
        if (doc.get("dataset_id") != NEWS or not doc.get("result_id") or p.get("coin_id") != coin
                or p.get("language", "en") != language or p.get("type") != "news"
                or p.get("page", 1) != number or p.get("per_page", 10) != size
                or not isinstance(rows, list) or len(rows) > size or doc.get("row_count") != len(rows)
                or any(v.get(k) for v in (doc, doc["result"]) for k in ("truncated", "error"))
                or cutoff is not None and observed > cutoff):
            raise ValueError("Check saved news source, cutoff, selection, page order and counts")
        coverage.append(dict(receipt=doc["result_id"], observed_at=doc["saved_at"], page=number,
                             rows=len(rows), per_page=size))
        for rank, row in enumerate(rows, 1):
            ref = f"{number}:{rank}"
            issue = None
            tags = row.get("related_coin_ids")
            url = link(row.get("url"))
            try:
                published = timestamp(row.get("posted_at"))
            except ValueError:
                published = None
            if row.get("type") != "news" or not isinstance(tags, list) or coin not in tags:
                issue = "missing_type_or_coin_tag"
            elif published is None or not 0 < published <= observed:
                issue = "unknown_or_future_publication"
            elif start is not None and published < start:
                issue = "before_window"
            elif not url or not isinstance(row.get("title"), str) or not row["title"].strip():
                issue = "missing_link_or_title"
            if issue:
                excluded.append(dict(article=ref, reason=issue))
                continue
            metadata = dict(title=row["title"], source=row.get("source_name"), posted_at=row["posted_at"],
                            related_coin_ids=tags, url=url)
            if url in seen:
                previous = seen[url]
                if articles[previous]["metadata"] != metadata:
                    raise ValueError("Conflicting versions of the same link require review")
                duplicates.append(dict(article=ref, duplicate_of=previous))
                continue
            seen[url] = ref
            articles[ref] = dict(metadata=metadata, original_url=row["url"], receipt=doc["result_id"],
                                 published_s=published, observed_s=observed)
    times = [timestamp(p["observed_at"]) for p in coverage]
    if start is not None and not 0 < start < max(times):
        raise ValueError("Require an earlier positive window start")
    return dict(coin_id=coin, language=language, articles=articles, coverage=coverage, excluded=excluded,
                duplicate_links=duplicates, smallest_observation_s=min(times), largest_observation_s=max(times),
                pagination="open" if coverage[-1]["rows"] == size else "short_page",
                retain_as_baseline=not excluded and not duplicates and all(p["rows"] for p in coverage))


def compare(now, previous):
    if previous and (not previous["retain_as_baseline"]
                     or previous["largest_observation_s"] >= now["smallest_observation_s"]
                     or [p["per_page"] for p in now["coverage"]] !=
                     [p["per_page"] for p in previous["coverage"]]):
        raise ValueError("Use an earlier valid page set with the same scope and size")
    old = {r["metadata"]["url"]: r for r in previous["articles"].values()} if previous else {}
    for item in now["articles"].values():
        before = old.get(item["metadata"]["url"])
        item["first_observed_in_inputs_s"] = before["observed_s"] if before else item["observed_s"]
        item["comparison"] = ("baseline" if not previous else
                              "unchanged" if before and item["metadata"] == before["metadata"] else
                              "changed_metadata" if before else
                              "late_capture" if item["published_s"] <= previous["largest_observation_s"]
                              else "new_on_page")
        if before and item["comparison"] == "changed_metadata":
            item["previous_metadata"] = before["metadata"]
    now["baseline_coverage"] = previous["coverage"] if previous else None

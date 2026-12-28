"""Group tagged news reports and keep inspected originals separate from leads."""
import argparse
import json

from news_pages import NEWS, compare, link, pages
from skill_inputs import data_directory, read_input


def group_reports(articles, groups):
    clusters, assigned = {}, set()
    for group in groups:
        key = group["event"], group["version"]
        refs = group["articles"]
        if (not all(isinstance(v, str) and v.strip() for v in key) or key in clusters
                or not isinstance(refs, list) or not refs or not all(isinstance(r, str) for r in refs)
                or len(set(refs)) != len(refs) or not set(refs) <= articles.keys() or assigned.intersection(refs)):
            raise ValueError("Supply distinct event versions and disjoint eligible article references")
        assigned.update(refs)
        times = [articles[r]["published_s"] for r in refs]
        labels = {articles[r]["metadata"]["source"] for r in refs}
        clusters[key] = dict(event=key[0], version=key[1], articles=refs, report_count=len(refs),
                             outlets=sorted(label for label in labels if label),
                             first_report_s=min(times), latest_report_s=max(times),
                             reviewed_origins={}, distinct_reviewed_publishers=None, first_supported_s=None)
    return clusters, sorted(set(articles) - assigned, key=lambda r: tuple(map(int, r.split(":"))))


def review_origins(clusters, reviews, as_of):
    claimed, assignments = {}, set()
    for review in reviews:
        key = review["event"], review["version"]
        group = clusters.get(key)
        article = review["article"]
        origin = link(review["origin_url"])
        publisher = review["origin_publisher"].casefold().strip()
        public, checked = review["public_s"], review["checked_s"]
        if (not group or article not in group["articles"] or not origin or not publisher
                or any(type(v) is not int for v in (public, checked)) or not 0 < public <= checked <= as_of):
            raise ValueError("An inspected source needs a matching group and dated attribution by the cutoff")
        if (article, origin) in assignments:
            raise ValueError("Duplicate origin assignment")
        assignments.add((article, origin))
        if claimed.setdefault((key, origin), (publisher, public)) != (publisher, public):
            raise ValueError("Conflicting attribution")
        group["reviewed_origins"].setdefault(publisher, []).append(
            dict(article=article, origin_url=origin, public_s=public, checked_s=checked))
        group["distinct_reviewed_publishers"] = len(group["reviewed_origins"])
        group["first_supported_s"] = min(group["first_supported_s"] or public, public)


def discover(docs, coin, language, end, groups=(), reviews=(), prior=(), start=None):
    now = pages(docs, coin, language, end, start)
    previous = pages(prior, coin, language, end) if prior else None
    compare(now, previous)
    clusters, unassigned = group_reports(now["articles"], groups)
    review_origins(clusters, reviews, end)
    return dict(**now, cutoff_s=end, start_s=start, unassigned=unassigned,
                grouped_events=len({k[0] for k in clusters}),
                reviewed_events=len({k[0] for k, v in clusters.items() if v["reviewed_origins"]}),
                clusters=sorted(clusters.values(), key=lambda g: -g["latest_report_s"]),
                comparison="observed_pages" if previous else "initial")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary")
    p.add_argument("--coin", required=True)
    p.add_argument("--language", default="en")
    p.add_argument("--end", "--as-of", type=int, required=True)
    p.add_argument("--start", type=int)
    for flag in ("add", "prior"):
        p.add_argument("--" + flag, action="append", default=[])
    for flag in ("group", "review"):
        p.add_argument("--" + flag, type=json.loads, action="append", default=[])
    args = p.parse_args()
    root = data_directory(args.primary)
    docs = [read_input(args.primary, dataset=NEWS)] + [read_input(v, root, NEWS) for v in args.add]
    prior = [read_input(v, root, NEWS) for v in args.prior]
    report = discover(docs, args.coin, args.language, args.end, args.group, args.review, prior, args.start)
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()

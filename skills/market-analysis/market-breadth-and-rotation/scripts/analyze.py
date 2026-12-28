"""Market breadth and rotation from saved Aleph receipts."""

import argparse
import json
import math
from statistics import median
from datetime import datetime

from skill_inputs import data_directory, read_input


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def pct(value, base):
    if number(value) and number(base) and base > 0:
        return 100 * value / base


def read(value, folder=None):
    doc = read_input(value, folder)
    payload = doc["result"]
    for part in (doc, payload, payload.get("meta", {})):
        check(
            not any(part.get(k) for k in ("error", "partial", "truncated", "has_more")),
            "Incomplete receipt. Narrow the request or retrieve complete evidence.",
        )
    stamp = doc.get("queried_at") or doc.get("saved_at")
    check(isinstance(stamp, str), "Missing retrieval timestamp")
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    check(when.utcoffset() is not None, "A UTC offset is required")
    doc["at"] = when.timestamp()
    doc["dataset_id"] = doc["dataset_id"].removeprefix("data:")
    return doc


def pages(docs, dataset, table, order, skew):
    times = [d["at"] for d in docs]
    check(
        skew >= 0 and max(times) - min(times) <= skew * 60, "Pages exceed the selected collection tolerance"
    )
    items = {}
    for page, d in enumerate(docs, 1):
        query = d["params"]
        check(d["dataset_id"] == dataset and query.get("page", 1) == page, "Unexpected dataset or page")
        check(query.get("order", order) == order, "Unexpected ordering")
        scope = {k: v for k, v in query.items() if k != "page"}
        if page == 1:
            first = scope
        check(first == scope, "Inconsistent page scope")
        rows = d["result"][table]
        size = query.get("per_page")
        if size is None:
            check(len(docs) == 1, "Specify page size for pagination")
        else:
            check(0 < size and len(rows) <= size and (len(rows) == size or page == len(docs)), "Page gap")
        for row in rows:
            key = row.get("id")
            check(isinstance(key, str) and key.strip() and key not in items, "Missing or duplicate ID")
            items[key] = row
    return items, size is None or len(rows) == size


def options(parser):
    parser.add_argument(
        "--max-skew-min", type=int, default=10, help="Maximum separation of paired observations in minutes"
    )
    parser.add_argument(
        "--verified-global", action="store_true",
        help="Confirm each original request omitted coin and category filters before using a full ranked board with saved defaults",
    )
    parser.add_argument("--top", type=int, default=100)
    parser.add_argument("--period", choices=("1h", "24h", "7d", "14d", "30d", "200d", "1y"), default="24h")
    parser.add_argument("--exclude", action="append", default=[], metavar="COIN_ID")
    parser.add_argument("--previous", action="append", default=[], metavar="ID")
    parser.add_argument("--max-age-min", type=int, default=60)


class Ranking:
    def __init__(self, docs, args):
        rows, self.more = pages(docs, "market.coins.markets", "coins", "market_cap_desc", args.max_skew_min)
        p = docs[0]["params"]
        check(p.get("vs_currency") == "usd" and not p.get("category"), "Use the global USD board without filters")
        filters = (p.get("ids"), p.get("names"), p.get("symbols"))
        self.saved_defaults = any(filters)
        if self.saved_defaults:
            # Some v1.0.0 receipts echo example coin filters even for a global request.
            # Require the original request and independently check every rank before allowing them.
            check(
                filters == ("bitcoin", "Bitcoin", "btc")
                and all(d.get("dataset_version") == "1.0.0" and d.get("result_id") for d in docs)
                and args.verified_global
                and p.get("order") == "market_cap_desc"
                and len(rows) >= args.top
                and next(iter(rows)) == "bitcoin"
                and all(r.get("market_cap_rank") == n for n, r in enumerate(rows.values(), 1)),
                "Use the global USD board without filters. For complete saved boards with the three Bitcoin "
                "defaults, check the original unfiltered request before passing --verified-global.",
            )
        self.wrapped = p.get("include_rehypothecated", False)
        self.first, self.last = min(d["at"] for d in docs), max(d["at"] for d in docs)
        self.ranks, self.returns, self.caps = {}, {}, {}
        collected = {r["id"]: d["at"] for d in docs for r in d["result"]["coins"]}
        self.excluded_quotes = {}
        self.stale, self.no_time, self.updates, self.unranked = [], [], {}, []
        seen = set()
        for key, row in rows.items():
            rank = row.get("market_cap_rank")
            if rank is None:
                self.unranked.append(key)
                continue
            check(type(rank) is int and rank > 0 and rank not in seen, "Ambiguous rank")
            seen.add(rank)
            if rank > args.top:
                continue
            self.ranks[key] = rank
            if row.get("last_updated"):
                stamp = datetime.fromisoformat(row["last_updated"].replace("Z", "+00:00"))
                check(stamp.utcoffset() is not None, "Source needs timezone")
                self.updates[key] = stamp.timestamp()
                if (
                    stamp.timestamp() > collected[key]
                    or self.last - stamp.timestamp() > args.max_age_min * 60
                ):
                    self.excluded_quotes[key] = dict(
                        reason="future" if stamp.timestamp() > collected[key] else "stale",
                        last_updated=row["last_updated"],
                        retrieved_s=collected[key],
                    )
                    self.stale.append(key)
                    continue
            else:
                self.no_time.append(key)
                continue
            cap = row.get("market_cap")
            if number(cap) and cap >= 0:
                self.caps[key] = cap
            value = row.get(f"price_change_percentage_{args.period}_in_currency")
            if value is None and args.period == "24h":
                value = row.get("price_change_percentage_24h")
            if number(value) and value >= -100:
                self.returns[key] = value
        check(len(self.ranks) != 1, "Single coin evidence cannot establish breadth")
        self.ids = [k for k in sorted(self.ranks, key=self.ranks.get) if k not in args.exclude]

    def summarize(self, ids):
        observed = [key for key in ids if key in self.returns]
        values = [self.returns[k] for k in observed]
        weighted = [k for k in observed if self.caps.get(k, 0) > 0]
        weight = sum(self.caps[k] for k in weighted)
        up, down = sum(x > 0 for x in values), sum(x < 0 for x in values)
        paired = sum(self.returns[k] for k in weighted) / len(weighted) if weighted else None
        cap_mean = sum(self.returns[k] * self.caps[k] for k in weighted) / weight if weight else None
        return dict(
            eligible=len(ids),
            valid=len(values),
            advancing=up,
            declining=down,
            unchanged=values.count(0),
            advancing_pct=pct(up, len(values)),
            median_pct=median(values) if values else None,
            equal_pct=sum(values) / len(values) if values else None,
            weighted_count=len(weighted),
            current_cap_weighted_pct=cap_mean,
            same_members_equal_pct=paired,
            weighting_gap_pp=cap_mean - paired if weighted else None,
        )


def cohorts(top):
    for lo, hi in ((1, 10), (11, 50), (51, 100), (101, 250), (251, top)):
        if lo <= top:
            yield lo, min(hi, top)


def migration(old, now, args):
    check(
        old.last < now.first and old.wrapped == now.wrapped,
        "Need an earlier board with identical inclusion",
    )
    check(len(old.ranks) == len(now.ranks) == args.top, "Migration requires complete rank sets")
    common = [k for k in old.ids if k in now.ids]
    repeated = [
        k for k in common if k in old.updates and k in now.updates and now.updates[k] <= old.updates[k]
    ]
    check(not common or len(repeated) < len(common), "No new source updates")
    paired = [k for k in common if k in old.returns and k in now.returns and k not in repeated]
    groups = {}
    for low, high in cohorts(args.top):
        ids = [k for k in paired if low <= old.ranks[k] <= high]
        a = old.summarize(ids)["advancing_pct"]
        b = now.summarize(ids)["advancing_pct"]
        groups[f"{low}-{high}"] = dict(
            matched=len(ids), previous_pct=a, current_pct=b, breadth_change_pp=b - a if ids else None
        )
    horizon = {
        "1h": 3600,
        "24h": 86400,
        "7d": 7 * 86400,
        "14d": 14 * 86400,
        "30d": 30 * 86400,
        "200d": 200 * 86400,
        "1y": 365 * 86400,
    }
    return dict(
        comparison="rolling_return_snapshots",
        previous_saved_filter_defaults=old.saved_defaults,
        potential_overlap=now.first - old.last < horizon[args.period],
        entries=sorted(now.ranks.keys() - old.ranks.keys()),
        exits=sorted(old.ranks.keys() - now.ranks.keys()),
        places_gained={k: old.ranks[k] - now.ranks[k] for k in now.ranks if k in old.ranks},
        elapsed_s=now.first - old.first,
        unchanged_or_older_updates=repeated,
        unverified_time_ids=sorted(set(old.no_time + now.no_time)),
        initial_cohorts=groups,
    )


def analyze(docs, args, previous):
    check(args.top >= 2 and args.max_age_min > 0, "Select at least two ranks and a positive age")
    r = Ranking(docs, args)
    check(len(r.ids) != 1, "A single eligible coin cannot establish breadth")
    summary = r.summarize(r.ids)
    complete = len(r.ranks) == args.top
    btc = r.returns.get("bitcoin")
    peers = [k for k in r.ids if k != "bitcoin" and k in r.returns and btc is not None]
    beats = sum(r.returns[k] > btc for k in peers)
    eth = r.returns.get("ethereum")
    caps = r.caps
    top10 = sum(caps.get(k, 0) for k, n in r.ranks.items() if n <= 10)
    groups = {
        f"{lo}-{hi}": r.summarize([k for k in r.ids if lo <= r.ranks[k] <= hi])
        for lo, hi in cohorts(args.top)
    }
    # Bound participation even if all missing ranks and returns went in one direction.
    missing = args.top - len(r.ranks)
    possible = len(r.ids) + missing
    bounds = [
        pct(summary["advancing"], possible),
        pct(possible - summary["declining"] - summary["unchanged"], possible),
    ]
    out = dict(
        scope="current_rank_sample",
        saved_filter_defaults=r.saved_defaults,
        max_skew_min=args.max_skew_min,
        period=args.period,
        top=args.top,
        ranks=r.ranks,
        board_complete=complete,
        missing_ranks=missing,
        pagination_open=r.more,
        unranked=r.unranked,
        stale_or_future_ids=r.stale,
        excluded_quotes=r.excluded_quotes,
        oldest_valid_update_s=min((r.updates[k] for k in r.returns if k in r.updates), default=None),
        newest_valid_update_s=max((r.updates[k] for k in r.returns if k in r.updates), default=None),
        unverified_time_ids=r.no_time,
        max_age_min=args.max_age_min,
        exclusions=sorted(set(args.exclude)),
        breadth=summary,
        advancing_bounds_pct=bounds,
        cap_count=len(caps),
        top10_share_of_sample_pct=pct(top10, sum(caps.values()))
        if complete and len(caps) == len(r.ranks)
        else None,
        groups=groups,
        btc_pct=btc,
        comparable_peers=len(peers),
        beat_btc_count=beats,
        beat_btc_pct=pct(beats, len(peers)),
        eth_minus_btc_pp=eth - btc if eth is not None and btc is not None else None,
    )
    if previous:
        out["migration"] = migration(Ranking(previous, args), r, args)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--add", action="append", default=[], metavar="ID")
    options(parser)
    args = parser.parse_args()
    folder = data_directory(args.receipt)
    docs = [read(args.receipt)] + [read(key, folder) for key in args.add]
    previous = [read(key, folder) for key in getattr(args, "previous", [])]
    if hasattr(args, "max_skew_min"):
        check(args.max_skew_min >= 0, "Nonnegative time tolerance required")
    report = analyze(docs, args, previous)
    report["evidence"] = [
        dict(dataset=d["dataset_id"], result_id=d["result_id"], retrieved_s=d["at"], params=d["params"])
        for d in docs + previous
    ]
    print(json.dumps(report, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()

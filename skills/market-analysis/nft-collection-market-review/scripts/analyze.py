"""Compare collection floors and rolling 24-hour volume in two denominations."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from statistics import median

from skill_inputs import data_directory, read_input

getcontext().prec = 90
DAY = 86400


class Invalid(ValueError):
    """A reason safe to return without echoing receipt contents."""


def check(valid, reason):
    if not valid:
        raise Invalid(reason)


def utc(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Require explicit UTC offsets")
    return stamp.astimezone(timezone.utc).timestamp()


def whole(value, minimum=0):
    check(type(value) is int and value >= minimum, "Invalid integer or negative count")
    return value


def number(value, positive=False):
    check(type(value) in (str, int, float, Decimal) and len(str(value)) <= 110, "Missing numeric field")
    result = Decimal(str(value))
    check(result.is_finite() and result >= 0 and (not positive or result > 0)
          and -100 <= result.as_tuple().exponent <= 100, "Invalid quantity or denominator")
    return result


def value(value, positive=False):
    n = float(number(value, positive))
    check(math.isfinite(n), "Value out of range")
    return n


def unique(items, minimum=1):
    check(len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or repeated identifier")
    return items


def ids(s, minimum=1):
    items = unique(s.split(","), minimum)
    check(all(re.fullmatch("[a-z0-9][a-z0-9._-]*", i) for i in items), "Use canonical comma-separated IDs")
    return items


def expect(doc, dataset, version="1.0.0"):
    check(doc.get("dataset_id") == dataset and doc.get("dataset_version") == version,
          "Unexpected dataset or contract version")
    return doc["params"], doc["result"]


def load(args):
    first = read_input(args.receipt)
    docs = [first] + [read_input(key, directory=data_directory(args.receipt)) for key in args.add]
    unique([d["result_id"] for d in docs])
    for d in docs:
        check(re.fullmatch("[0-9a-f]{32}", d["result_id"]) and utc(d["saved_at"]) <= utc(args.as_of),
              "Require saved receipts at or before the cutoff")
        for part in (d, d["result"], d["result"].get("meta", {})):
            check(not any(part.get(k) for k in ("partial", "truncated", "error", "errors", "has_more", "next_cursor")),
                  "Incomplete receipt or upstream error")
    return docs


def parser(description):
    p = argparse.ArgumentParser(description=description, allow_abbrev=False)
    p.add_argument("receipt", help="First L3 receipt file")
    p.add_argument("--add", action="append", default=[], help="Additional saved result ID in the same directory")
    p.add_argument("--as-of", required=True, help="Last permitted evidence time with UTC offset")
    return p


def run(p, analyze):
    args = p.parse_args()
    try:
        docs = load(args)
        report = analyze(args, docs)
        report.update(as_of=args.as_of, evidence=[{k: d[k] for k in ("result_id", "saved_at")} for d in docs])
        print(json.dumps(report, allow_nan=False, default=lambda n: format(n, "f")))
    except (ValueError, TypeError, ArithmeticError, KeyError, AttributeError, IndexError, OSError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, Invalid) else "Missing or malformed evidence"
        print(json.dumps({"status": "insufficient_evidence", "reason": message}))
        sys.exit(2)


def compare(doc, key, start, days):
    params, result = expect(doc, "market.nfts.market_chart")
    end = start + 2*days*DAY
    check(params["id"] == key and end <= utc(doc["saved_at"]), "Wrong collection or unfinished window")
    fields = ["floor_price_native", "h24_volume_native", "floor_price_usd", "h24_volume_usd"]
    series = {}
    for field in fields:
        series[field] = {}
        for r in result[field]:
            ms = whole(r["timestamp_ms"])
            if start*1000 <= ms < end*1000:
                check(ms not in series[field], "Repeated collection timestamp")
                n = r[field]
                series[field][ms] = value(n) if n is not None else None
    # Take the last reported timestamp each day. An unmatched or incomplete close stays missing.
    points = {}
    for ms in sorted(set.union(*(set(m) for m in series.values()))):
        points[(ms//1000-start)//DAY] = ms
    sample = [points.get(i) for i in range(2*days)]
    missing = [i for i, ms in enumerate(sample)
               if ms is None or any(x.get(ms) is None for x in series.values())
               or not series[fields[0]][ms] or not series[fields[2]][ms]]
    if missing:
        return dict(id=key, state="unknown", paired_days=len(sample)-len(missing), missing_day_offsets=missing)
    metrics = {}
    for field, marks in series.items():
        prior = median(marks[t] for t in sample[:days])
        later = median(marks[t] for t in sample[days:])
        metrics[field] = dict(prior=prior, later=later, change_pct=100*(later/prior-1) if prior else None)
    increases = [m["later"] > m["prior"] for m in metrics.values()]
    state = "confirmed_in_both_units" if all(increases) else "mixed_or_flat"
    return dict(id=key, state=state, paired_days=len(sample), daily_timestamp_ms=sample, metrics=metrics)


def analyze(a, docs):
    group = ids(a.ids)
    absent = set(ids(a.unavailable)) if a.unavailable else set()
    check(1 <= a.days <= 180 and a.start >= 0 and a.start % DAY == 0 and absent < set(group)
          and len(group)-len(absent) == len(docs),
          "Use adjacent whole UTC days and identify every unavailable chart explicitly")
    sources = iter(docs)
    rows = [dict(id=k, state="unknown", paired_days=0, reason="no_chart_receipt",
                 missing_day_offsets=list(range(2*a.days))) if k in absent
            else compare(next(sources), k, a.start, a.days) for k in group]
    return dict(status="collection_panel", days_per_window=a.days, rows=rows,
                comparable=sum(r["state"] != "unknown" for r in rows), realizable_price=None)


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--ids", required=True)
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--unavailable", help="Requested IDs with no saved chart, comma-separated")
    p.add_argument("--days", type=int, default=7)
    run(p, analyze)

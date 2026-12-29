"""Compare realized volatility and pairwise correlation on fixed daily panels."""
import argparse
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from itertools import combinations
from statistics import correlation, median, stdev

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


def daily(docs, coins, start, steps):
    check(len(docs) == len(coins) and 1 <= steps <= 3650 and start >= 0 and start % DAY == 0,
          "One chart per coin and a bounded UTC midnight grid required")
    end = start + steps * DAY
    series = {}
    gaps = {}
    for doc, coin in zip(docs, coins):
        p, data = expect(doc, "market.coin_charts.market_chart_range")
        check(p["id"] == coin and p["vs_currency"] == "usd" and p.get("interval", "daily") == "daily"
              and int(p["from"]) <= start and int(p["to"]) >= end and end <= utc(doc["saved_at"]),
              "Wrong coin, currency or range")
        by_time = {}
        for row in data["prices"]:
            ms = whole(row["timestamp_ms"])
            if start*1000 <= ms <= end*1000:
                check(ms % (DAY*1000) == 0 and ms not in by_time, "Off-grid or duplicate daily price")
                by_time[ms] = value(row["price"], True) if row.get("price") is not None else None
        series[coin] = [by_time.get((start + i*DAY)*1000) for i in range(steps+1)]
        missing = [start + i*DAY for i, v in enumerate(series[coin]) if v is None]
        if missing:
            gaps[coin] = missing
    return series, gaps


def analyze(a, docs):
    keys = ids(a.ids, 2)
    check(3 <= a.days <= 1825, "Require at least three daily returns per window")
    prices, gaps = daily(docs, keys, a.start, 2*a.days)
    if gaps:
        return dict(status="missing_grid", missing_utc_seconds=gaps, co_movement=None)
    windows = []
    for offset in (0, a.days):
        returns = {k: [v[i+1]/v[i]-1 for i in range(offset, offset+a.days)] for k, v in prices.items()}
        sigma = {k: stdev(r)*100 for k, r in returns.items()}
        pairs = [correlation(returns[k], returns[j]) for k, j in combinations(keys, 2) if sigma[k] and sigma[j]]
        windows.append(dict(start=a.start+offset*DAY, returns_per_asset=a.days, median_daily_vol_pct=median(sigma.values()),
                            pair_count=len(pairs), median_correlation=median(pairs) if pairs else None,
                            constant_assets=[k for k in keys if not sigma[k]]))
    early, late = windows
    delta = late["median_daily_vol_pct"] - early["median_daily_vol_pct"]
    comparable = all(not w["constant_assets"] for w in windows)
    change = late["median_correlation"] - early["median_correlation"] if comparable else None
    return dict(status="adjacent_windows", ids=keys, windows=windows, daily_vol_change_pp=delta,
                correlation_change=change, both_rose=(delta > 0 and change > 0) if comparable else None)


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--ids", required=True)
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--days", type=int, default=30)
    run(p, analyze)

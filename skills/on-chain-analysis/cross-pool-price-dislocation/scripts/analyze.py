"""Measure synchronous close dispersion and consecutive observed breaches."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext

from skill_inputs import data_directory, read_input

getcontext().prec = 90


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


def address(s, *, zero=False):
    check(isinstance(s, str) and re.fullmatch("0x[0-9a-fA-F]{40}", s) and (zero or int(s, 16)),
          "Require a full EVM address")
    return s.lower()


def unique(items, minimum=1):
    check(len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or repeated identifier")
    return items


def one(rows):
    check(isinstance(rows, list) and len(rows) == 1, "Expected exactly one record")
    return rows[0]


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


def analyze(a, docs):
    pools = unique([address(x) for x in a.pools.split(",")], 2)
    target, threshold = address(a.token), number(a.band_bps)
    check(len(docs) == len(pools) and 0 <= a.start < a.end and a.start % 3600 == a.end % 3600 == 0
          and a.end-a.start <= 1000*3600, "Use one receipt per pool and closed UTC hours")
    panels = {}
    for doc, pool in zip(docs, pools):
        p, data = expect(doc, "onchain:charts:pool_ohlcv", "2.0.0")
        ctx = one(data["context"])
        base, quote = unique([address(ctx[s]["address"]) for s in ("base", "quote")])
        side = p.get("token", "base").lower()
        selected = {"base": base, "quote": quote}.get(side, side)
        check(target in (base, quote) and selected == target,
              f"Pool {pool} does not report the requested token. Do not invert a USD close.")
        check(p["network"] == "eth" and address(p["pool_address"]) == pool and p["timeframe"] == "hour"
              and p.get("aggregate", "1") == "1" and p.get("currency", "usd") == "usd"
              and p.get("include_empty_intervals", False) is False and a.end <= utc(doc["saved_at"]),
              "Wrong pool, clock or currency")
        marks = panels[pool] = {}
        for row in data["candles"]:
            t = whole(row["timestamp"])
            if a.start <= t < a.end:
                check(t % 3600 == 0 and t not in marks, "Duplicate or off-grid candle")
                volume = number(row["volume"])
                marks[t] = (number(row["close"], True), volume) if volume else None
    rows, missing = [], []
    longest = streak = 0
    for t in range(a.start, a.end, 3600):
        points = {k: v.get(t) for k, v in panels.items()}
        if None in points.values():
            missing.append(t)
            streak = 0
            continue
        prices = {k: pair[0] for k, pair in points.items()}
        volumes = {k: pair[1] for k, pair in points.items()}
        high, low = max(prices.values()), min(prices.values())
        spread = 10000*(high-low)/low
        streak = streak+1 if spread > threshold else 0
        longest = max(longest, streak)
        rows.append(dict(hour=t, usd_closes=prices, reported_volume=volumes, gap_bps=spread,
                         above_band=spread > threshold))
    return dict(status="observed_hours" if rows else "no_common_hours", rows=rows, missing_hours=missing,
                longest_consecutive_hours=longest if rows else None, token=target, band_bps=threshold,
                executable_depth=None)


if __name__ == "__main__":
    p = parser(__doc__)
    for name in ("token", "pools", "band-bps"):
        p.add_argument("--" + name, required=True)
    for name in ("start", "end"):
        p.add_argument("--" + name, type=int, required=True)
    run(p, analyze)

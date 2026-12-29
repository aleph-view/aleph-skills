"""Recheck a frozen market watchlist under the original two screening rules."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext

from skill_inputs import data_directory, read_input

getcontext().prec = 90
MARKETS = "market.coins.markets"


class Invalid(ValueError):
    """A reason safe to return without echoing receipt contents."""


def check(valid, reason):
    if not valid:
        raise Invalid(reason)


def utc(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Require explicit UTC offsets")
    return stamp.astimezone(timezone.utc).timestamp()


def number(value, positive=False):
    check(type(value) in (str, int, float, Decimal) and len(str(value)) <= 110, "Missing numeric field")
    result = Decimal(str(value))
    check(result.is_finite() and result >= 0 and (not positive or result > 0)
          and -100 <= result.as_tuple().exponent <= 100, "Invalid quantity or denominator")
    return result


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


def market(doc, group, max_age):
    params, data = expect(doc, MARKETS)
    rows = data["coins"]
    check(params["vs_currency"] == "usd" and params.get("page", 1) == 1
          and ids(params["ids"]) == group and not params.get("category")
          and len(rows) <= len(group) <= params.get("per_page", 100) and 0 <= max_age,
          "Request the frozen IDs in order on one USD page")
    result = {}
    for i, row in enumerate(rows):
        key = row["id"]
        check(key in group and key not in result, "Unexpected or duplicate coin")
        t = utc(row["last_updated"]) if row.get("last_updated") else None
        check(t is None or t <= utc(doc["saved_at"]), "Future market mark")
        result[key] = (i, row if t is not None and utc(doc["saved_at"]) - t <= max_age else None)
    return result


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
    before, after = docs
    group = ids(a.ids)
    check(utc(before["saved_at"]) < utc(after["saved_at"]), "Need a later observation")
    limits = [number(a.min_cap, True), number(a.min_volume, True)]
    old, new = (market(doc, group, a.max_age) for doc in docs)
    rows = []
    for key in group:
        i, prev = old.get(key, (None, None))
        j, now = new.get(key, (None, None))
        fields = ("market_cap", "total_volume")
        check(prev and all(number(prev[k]) >= limit for k, limit in zip(fields, limits)),
              "The initial list must satisfy both original rules")
        state, failed = "unknown", []
        reason = "absent" if j is None else "stale_or_undated" if now is None else "missing_metric"
        if now and utc(now["last_updated"]) <= utc(prev["last_updated"]):
            reason = "no_new_mark"
        if now and utc(now["last_updated"]) > utc(prev["last_updated"]) and all(now.get(k) is not None for k in fields):
            failed = [k for k, limit in zip(fields, limits) if number(now[k]) < limit]
            state = ("retain", "recheck", "exit")[len(failed)]
        rows.append(dict(id=key, state=state, failed=failed, before_index=i, after_index=j,
                         unknown_reason=reason if state == "unknown" else None,
                         before_time=prev["last_updated"], after_time=now["last_updated"] if now else None,
                         before=[prev[k] for k in fields], after=[now.get(k) for k in fields] if now else None))
    counts = {s: sum(r["state"] == s for r in rows) for s in ("retain", "recheck", "exit", "unknown")}
    return dict(status="frozen_list", fields_usd=fields, thresholds_usd=limits,
                known_pct=100*(len(group)-counts["unknown"])/len(group), counts=counts, rows=rows)


if __name__ == "__main__":
    p = parser(__doc__)
    for name in ("ids", "min-cap", "min-volume"):
        p.add_argument("--" + name, required=True)
    p.add_argument("--max-age", type=int, default=600)
    run(p, analyze)

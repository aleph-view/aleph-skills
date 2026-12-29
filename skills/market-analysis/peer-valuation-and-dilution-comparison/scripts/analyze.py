"""Compare peer valuation ranks using exactly the same complete pairs."""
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
    doc, = docs
    group = ids(a.ids, 2)
    marks = market(doc, group, a.max_age)
    pairs, unknown = [], []
    for key in group:
        index, row = marks.get(key, (None, None))
        if not row or not row.get("market_cap") or not row.get("fully_diluted_valuation"):
            unknown.append(key)
            continue
        cap = number(row["market_cap"])
        fdv = number(row["fully_diluted_valuation"])
        if min(cap, fdv) == 0:
            unknown.append(key)
            continue
        pairs.append(dict(id=key, index=index, cap_usd=cap, fdv_usd=fdv, premium_pct=100*(fdv-cap)/cap,
                          updated_at=row["last_updated"]))
    check(len(pairs) >= 2, "Fewer than two comparable pairs")
    for row in pairs:
        for measure in ("cap", "fdv"):
            key = measure + "_usd"
            row[measure + "_rank"] = 1 + sum(item[key] > row[key] for item in pairs)
        row["overtakes"] = [x["id"] for x in pairs
                            if row["cap_usd"] < x["cap_usd"] and row["fdv_usd"] > x["fdv_usd"]]
    return dict(status="paired_peers", rows=pairs, unranked=unknown, requested=len(group))


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--ids", required=True)
    p.add_argument("--max-age", type=int, default=600)
    run(p, analyze)

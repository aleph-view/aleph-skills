"""Compare pool concentration and transaction size before and after removing one outlier."""
import argparse
import json
import math
import re
import sys
from collections import defaultdict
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


def address(s, *, zero=False):
    check(isinstance(s, str) and re.fullmatch("0x[0-9a-fA-F]{40}", s) and (zero or int(s, 16)),
          "Require a full EVM address")
    return s.lower()


def word(s):
    check(isinstance(s, str) and re.fullmatch("0x[0-9a-fA-F]{64}", s), "Require exactly 32 bytes")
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


def pool_id(row):
    """Preserve the entire provider key, including each manager and pool component."""
    key = row["pool_address"]
    venue = row.get("pool_dex")
    if venue == "uniswap-v4-ethereum":
        check(int(word(key), 16) != 0, "Missing Uniswap v4 pool ID")
        return key.lower()
    if venue == "ekubo-v3-ethereum":
        manager, pool = key.split("-")
        check(int(word(pool), 16) != 0, "Missing Ekubo pool ID")
        return address(manager)+"-"+pool.lower()
    return address(key)


def describe(fills):
    if not fills:
        return None
    tx, pools = defaultdict(float), defaultdict(float)
    for h, pool, usd in fills:
        tx[h] += usd
        pools[pool] += usd
    total = sum(tx.values())
    return dict(transactions=len(tx), volume_usd=total, median_gross_tx_usd=median(tx.values()),
                pool_count=len(pools), top_pool_share_pct=100*max(pools.values())/total,
                pool_hhi=sum((v/total)**2 for v in pools.values()))


def window(doc, owner, start, end):
    p, d = expect(doc, "onchain:wallets:trades")
    check(p["network"] == "eth" and address(p["address"]) == owner and not p.get("token")
          and not p.get("cursor") and one(d["context"])["next_cursor"] is None
          and p.get("include_anomalous", False) is False and int(p["from"]) == start and int(p["to"]) == end
          and utc(doc["saved_at"]) >= end and len(d["trades"]) <= p.get("per_page", 100),
          "Need a complete matching single-page wallet window")
    fills, seen, totals = [], set(), defaultdict(float)
    for row in d["trades"]:
        rid = row["resource_id"]
        check(rid and rid not in seen and start <= utc(row["block_timestamp"]) < end
              and address(row["tx_from_address"]) == owner and row["is_anomalous"] is False,
              "Mismatched sender, time, anomaly flag or trade key")
        seen.add(rid)
        h, pool, usd = word(row["tx_hash"]), pool_id(row), value(row["volume_in_usd"], True)
        totals[h] += usd
        fills.append((h, pool, usd))
    largest = min(totals, key=lambda h: (-totals[h], h)) if totals else None
    return dict(start=start, end=end, all=describe(fills), excluded_tx=largest,
                without_largest=describe([r for r in fills if r[0] != largest])), set(totals)


def analyze(a, docs):
    check(0 <= a.start and 0 < a.seconds <= 30*DAY and len(docs) == 2, "Need two equal complete windows")
    (before, first), (after, second) = [window(doc, address(a.owner), a.start+i*a.seconds, a.start+(i+1)*a.seconds)
                                        for i, doc in enumerate(docs)]
    check(not first & second, "Transaction occurs in both periods")
    def diff(view):
        if before[view] and after[view]:
            return {k: after[view][k]-before[view][k] for k in ("median_gross_tx_usd", "pool_hhi")}
    return dict(status="observed_swaps" if before["all"] and after["all"] else "no_comparable_swaps",
                before=before, after=after, delta=diff("all"),
                robust_delta=diff("without_largest"), wallet_profit=None)


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--owner", required=True)
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--seconds", type=int, required=True)
    run(p, analyze)

"""Check how much gross pool activity cancels within the same transaction."""
import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, getcontext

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


def graphql(doc, query, table, variables, start, end):
    check(doc["method"] == "graphql" and doc["query"].split() == query.split()
          and doc["variables"] == {**variables, "start": start, "end": end},
          "Require the original GraphQL selection and matching variables")
    begin, stop = utc(start), utc(end)
    saved = utc(doc["saved_at"])
    check(saved-4*DAY <= begin < stop <= saved, "Require a closed window inside the four-day source horizon")
    data = doc["result"]["data"]["EVM"]
    rows = data[table]
    count = one(data["totals"])["count"]
    cap = int(one(re.findall(r"limit: \{count: ([0-9]+)\}", query)))
    check(isinstance(rows, list) and str(count).isascii() and str(count).isdigit() and int(count) == len(rows) < cap, "Truncated or inconsistent GraphQL count")
    for row in rows:
        check(begin <= utc(row["Block"]["Time"]) < stop and int(row["Block"]["Number"]) > 0
              and row["TransactionStatus"]["Success"] is True, "Failed transaction or wrong time")
    return rows


QUERY = """query Observations($start: DateTime!, $end: DateTime!, $pool: String!) {
  EVM(network: eth, dataset: realtime) {
    DEXTrades(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Log: {SmartContract: {is: $pool}} Trade: {Success: true}} limit: {count: 100}) {
      Block { Time Number }
      TransactionStatus { Success }
      Transaction { Hash From } Log { SmartContract } Trade { Index Success Buy { Amount Currency { SmartContract } } Sell { Amount Currency { SmartContract } } }
    }
    totals: DEXTrades(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Log: {SmartContract: {is: $pool}} Trade: {Success: true}}) { count }
  }
}"""


def analyze(a, docs):
    doc, = docs
    pool, token = address(a.pool), address(a.token)
    rows = graphql(doc, QUERY, "DEXTrades", {"pool": pool}, a.start, a.end)
    seen, legs, origins = {}, defaultdict(list), {}
    pool_pair = None
    midpoint = (utc(a.start) + utc(a.end))/2
    for i, r in enumerate(rows):
        t, tx = r["Trade"], r["Transaction"]
        h, sender = word(tx["Hash"]), address(tx["From"])
        key = h, whole(t["Index"])
        origin = sender, utc(r["Block"]["Time"]), int(r["Block"]["Number"])
        check(t["Success"] is True and address(r["Log"]["SmartContract"]) == pool
              and origins.setdefault(h, origin) == origin, "Inconsistent pool transaction")
        buy, sell = t["Buy"], t["Sell"]
        pair = tuple(address(side["Currency"]["SmartContract"]) for side in (buy, sell))
        if pool_pair is None:
            pool_pair = frozenset(pair)
        check(frozenset(pair) == pool_pair, "One log emitter must correspond to one token pair")
        direction = [asset == token for asset in pair]
        check(sum(direction) == 1, "Target must occur on exactly one side of every trade")
        # The provider can restart Trade.Index at zero on another log of the same transaction.
        prior = seen.setdefault(key, [])
        check(not prior or (len(prior) == 1 and prior[0] == pair[::-1]),
              "Repeated or ambiguous trade key")
        prior.append(pair)
        bought, sold = number(buy["Amount"], True), number(sell["Amount"], True)
        signed = bought if direction[0] else -sold
        legs[h].append((i, signed))
    groups = []
    raw, retained = [set(), set()], [set(), set()]
    for h, items in legs.items():
        gross, net = sum(abs(x) for _, x in items), sum(x for _, x in items)
        sender, time, _ = origins[h]
        half = int(time >= midpoint)
        raw[half].add(sender)
        if gross == abs(net):
            retained[half].add(sender)
        groups.append(dict(tx=h, initiator=sender, half=half, indexes=[i for i, _ in items], gross=gross, signed=net, cancelled=gross-abs(net)))
    total = sum(g["gross"] for g in groups)
    netted = sum(abs(g["signed"]) for g in groups)
    return dict(status="pool_trade_sample" if groups else "empty_sample", pool=pool, token=token,
                raw_units=total, absolute_net_units=netted, cancelled_pct=100*(total-netted)/total if total else None,
                reciprocal_index_pairs=len(rows)-len(seen),
                flagged_transactions=sum(g["cancelled"] > 0 for g in groups),
                retained_after_exclusions_units=sum(g["gross"] for g in groups if g["cancelled"] == 0),
                midpoint_utc_seconds=midpoint, initiators=[len(x) for x in raw],
                retained_initiators=[len(x) for x in retained],
                participation_grew=len(retained[1]) > len(retained[0]) if all(raw) else None,
                transactions=groups, wallet_net_position=None, manipulation=None)


if __name__ == "__main__":
    p = parser(__doc__)
    for name in ("pool", "token", "start", "end"):
        p.add_argument("--" + name, required=True)
    run(p, analyze)

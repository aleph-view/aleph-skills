"""Classify transfers around a caller-defined public address set without assuming a sale."""
import argparse
import json
import re
import sys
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


QUERY = """query Observations($start: DateTime!, $end: DateTime!, $token: String!, $members: [String!]!) {
  EVM(network: eth, dataset: realtime) {
    Transfers(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Transfer: {Success: true Currency: {SmartContract: {is: $token}}} any: [{Transfer: {Sender: {in: $members}}}, {Transfer: {Receiver: {in: $members}}}]} limit: {count: 100}) {
      Block { Time Number }
      TransactionStatus { Success }
      Transaction { Hash Index } Transfer { Index Sender Receiver Amount Success Currency { SmartContract Fungible } }
    }
    totals: Transfers(where: {Block: {Time: {since: $start before: $end}} TransactionStatus: {Success: true} Transfer: {Success: true Currency: {SmartContract: {is: $token}}} any: [{Transfer: {Sender: {in: $members}}}, {Transfer: {Receiver: {in: $members}}}]}) { count }
  }
}"""


def transfers(doc, token, members, start, end, *, allow_reciprocal=False):
    rows = graphql(doc, QUERY, "Transfers", {"token": token, "members": members}, start, end)
    seen, positions, events = {}, {}, []
    for i, row in enumerate(rows):
        t, tx = row["Transfer"], row["Transaction"]
        key = word(tx["Hash"]), whole(t["Index"])
        src, dst = address(t["Sender"], zero=True), address(t["Receiver"], zero=True)
        check(t["Success"] is True and t["Currency"]["Fungible"] is True
              and address(t["Currency"]["SmartContract"]) == token and (src in members or dst in members),
              "Duplicate or unrelated transfer")
        pos = int(row["Block"]["Number"]), whole(tx["Index"]), row["Block"]["Time"]
        check(positions.setdefault(key[0], pos) == pos, "Inconsistent transfer transaction")
        prior = seen.setdefault(key, [])
        check(not prior or (allow_reciprocal and len(prior) == 1 and src != dst and prior[0] == (dst, src)),
              "Repeated or ambiguous transfer key")
        prior.append((src, dst))
        events.append(dict(index=i, block=pos[0], tx_index=pos[1], hash=key[0],
                           transfer=key[1], sender=src, receiver=dst, units=number(t["Amount"])))
    return sorted(events, key=lambda e: (e["block"], e["tx_index"], e["transfer"]))


def analyze(a, docs):
    doc, = docs
    group = unique([address(x) for x in a.members.split(",")])
    token, minimum = address(a.token), number(a.minimum, True)
    events = transfers(doc, token, group, a.start, a.end, allow_reciprocal=True)
    totals = dict(inbound=0, outbound=0, internal=0, mint_or_burn=0, below_threshold=0)
    for event in events:
        src, dst = event["sender"], event["receiver"]
        if not int(src, 16) or not int(dst, 16):
            role = "mint_or_burn"
        elif src in group and dst in group:
            role = "internal"
        elif event["units"] < minimum:
            role = "below_threshold"
        else:
            role = "inbound" if dst in group else "outbound"
        event["class"] = role
        totals[role] += event["units"]
    return dict(status="observed_boundary" if events else "empty_sample", token=token, minimum=minimum,
                reciprocal_index_pairs=len(events)-len({(e["hash"], e["transfer"]) for e in events}),
                units_by_class=totals, net_large_inflow=totals["inbound"]-totals["outbound"] if events else None,
                events=events, venue_identity=None, sales=None)


if __name__ == "__main__":
    p = parser(__doc__)
    for field in ("token", "members", "minimum", "start", "end"):
        p.add_argument("--" + field, required=True)
    run(p, analyze)

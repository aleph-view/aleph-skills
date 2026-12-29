"""Check one node's head progression, finality lag and tip age."""
import argparse
import json
import re
import sys
from datetime import datetime, timezone

from skill_inputs import data_directory, read_input


class Invalid(ValueError):
    """A reason safe to return without echoing receipt contents."""


def check(valid, reason):
    if not valid:
        raise Invalid(reason)


def utc(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Require explicit UTC offsets")
    return stamp.astimezone(timezone.utc).timestamp()


def word(s):
    check(isinstance(s, str) and re.fullmatch("0x[0-9a-fA-F]{64}", s), "Require exactly 32 bytes")
    return s.lower()


def quantity(s):
    check(isinstance(s, str) and re.fullmatch("0x(?:0|[1-9a-f][0-9a-f]{0,63})", s), "Invalid RPC quantity")
    return int(s, 16)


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


def observation(doc, tag):
    p, data = expect(doc, "ethereum.eth_get_block_by_number")
    block = one(data["blocks"])["block"]
    height, stamp = quantity(block["number"]), quantity(block["timestamp"])
    saved = utc(doc["saved_at"])
    check(p["block"] == tag and p["full_transactions"] is False and stamp <= saved,
          "Wrong block tag or clock")
    return dict(number=height, hash=word(block["hash"]), parent=word(block["parentHash"]),
                timestamp=stamp, received=saved)


def analyze(a, docs):
    first, second, final = [observation(d, tag) for d, tag in zip(docs, ("latest", "latest", "finalized"), strict=True)]
    check(0 < a.max_age and first["received"] < second["received"] <= final["received"]
          and final["received"]-second["received"] <= a.max_skew
          and utc(a.as_of)-final["received"] <= a.max_skew
          and final["number"] <= second["number"] and final["timestamp"] <= second["timestamp"],
          "Inconsistent head and finality reads")
    gap = second["number"]-first["number"]
    if gap == 0:
        check(first["hash"] == second["hash"] and first["timestamp"] == second["timestamp"]
              and first["parent"] == second["parent"],
              "Head was replaced at the same height")
    else:
        check(gap == 1 and second["parent"] == first["hash"] and second["timestamp"] > first["timestamp"],
              "Need adjacent heads with a common parent link")
    for head in (first, second):
        if final["number"] < head["number"]:
            check(final["timestamp"] < head["timestamp"], "Finalized block clock contradicts the head")
        if final["number"] == head["number"]-1:
            check(final["hash"] == head["parent"], "Finalized block conflicts with parent link")
        if final["number"] == head["number"]:
            check(final["hash"] == head["hash"] and final["timestamp"] == head["timestamp"]
                  and final["parent"] == head["parent"],
                  "Conflicting finalized hash")
    age = second["received"]-second["timestamp"]
    return dict(status="single_source", heights=[first["number"], second["number"]], progressed=bool(gap),
                observed_seconds=second["received"]-first["received"], block_seconds=second["timestamp"]-first["timestamp"] if gap else None,
                tip_age_seconds=age, suspected_delay=age > a.max_age, finality_lag_blocks=second["number"]-final["number"],
                finality_lag_seconds=second["timestamp"]-final["timestamp"], network_outage=None)


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--max-age", type=int, required=True)
    p.add_argument("--max-skew", type=int, default=30)
    run(p, analyze)

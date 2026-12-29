"""Reconcile ERC-1967 implementation and admin slots against ordered proxy events."""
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


def address(s, *, zero=False):
    check(isinstance(s, str) and re.fullmatch("0x[0-9a-fA-F]{40}", s) and (zero or int(s, 16)),
          "Require a full EVM address")
    return s.lower()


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


IMPLEMENTATION = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
ADMIN = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
UPGRADED = "0xbc7cd75a20ee27fd9adebab32041f755214dbc6bffa90cc0225b39da2e5c2d3b"
ADMIN_CHANGED = "0x7e644d79422f17c01e4894b5f4f588d331ebfa28653d42ae832dc59e38c9798f"


def decode(encoded):
    check(word(encoded)[2:26] == "0"*24, "Malformed address word")
    return address("0x"+encoded[-40:])


def slot(doc, proxy, height, key):
    p, d = expect(doc, "ethereum.eth_get_storage_at")
    check(address(p["address"]) == proxy and p["storage_slot"] == key and quantity(p["block"]) == height,
          "Proxy, height or slot mismatch")
    return decode(one(d["storage"])["value"])


def analyze(a, docs):
    proxy = address(a.proxy)
    check(a.end > a.start > 0 and len(docs) == 5, "Need two increasing heights and five receipts")
    start, end = [[slot(docs[i+j], proxy, height, k) for j, k in enumerate((IMPLEMENTATION, ADMIN))]
                  for i, height in ((0, a.start), (2, a.end))]
    p, result = expect(docs[4], "ethereum.eth_get_logs")
    f = p["filter"]
    check(set(f) == {"address", "fromBlock", "toBlock"} and address(f["address"]) == proxy
          and quantity(f["fromBlock"]) == a.start+1 and quantity(f["toBlock"]) == a.end,
          "Require unfiltered proxy logs for the exact change interval")
    current, changes, seen = start.copy(), [], set()
    def order(row):
        return quantity(row["blockNumber"]), quantity(row["logIndex"])
    for log in sorted((r["log"] for r in result["logs"]), key=order):
        key = order(log)
        check(key not in seen and log["removed"] is False and address(log["address"]) == proxy
              and a.start < key[0] <= a.end, "Duplicate, removed or out-of-range log")
        seen.add(key)
        topics = log["topics"]
        if not topics or topics[0] not in (UPGRADED, ADMIN_CHANGED):
            continue
        if topics[0] == UPGRADED:
            check(len(topics) == 2 and log["data"] == "0x", "Malformed implementation event")
            i, new = 0, decode(topics[1])
        else:
            data = log["data"]
            check(len(topics) == 1 and len(data) == 130 and decode(data[:66]) == current[1],
                  "Admin event does not match prior state")
            i, new = 1, decode("0x"+data[66:])
        changes.append(dict(block=key[0], index=key[1], role=("implementation", "admin")[i],
                            previous=current[i], next=new, tx=word(log["transactionHash"])))
        current[i] = new
    check(current == end, "Events do not explain closing slots")
    return dict(status="matched_slot_endpoints", proxy=proxy, start=a.start, end=a.end, changes=changes,
                initial=start, final=end, controlling_person=None, effective_permissions=None)


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--proxy", required=True)
    p.add_argument("--start", type=int, required=True)
    p.add_argument("--end", type=int, required=True)
    run(p, analyze)

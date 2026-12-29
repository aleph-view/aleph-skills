"""Evaluate a single standard ERC-20 spender exposure at a pinned block."""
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


def analyze(a, docs):
    owner, token, spender = map(address, (a.owner, a.token, a.spender))
    check(len(docs) == 2 and 0 <= a.decimals <= 36 and a.block > 0, "Require two pinned reads and verified scale")
    owner_arg = owner[2:].zfill(64)
    calldata = ["0x70a08231"+owner_arg, "0xdd62ed3e"+owner_arg+spender[2:].zfill(64)]
    results = []
    for doc, expected in zip(docs, calldata):
        p, d = expect(doc, "ethereum.eth_call")
        call = p["transaction"]
        check(quantity(p["block"]) == a.block and address(call["to"]) == token
              and set(call) == {"to", "input"} and call["input"].lower() == expected,
              "Use only the matching balance and allowance reads for this block")
        results.append(int(word(one(d["calls"])["return_data"]), 16))
    balance, allowance = results
    exposed = min(balance, allowance)
    def units(n):
        return str(n) if not a.decimals else f"{n//10**a.decimals}.{n%10**a.decimals:0{a.decimals}d}"
    return dict(status="single_spender", token=token, owner=owner, spender=spender, block=a.block,
                decimals=a.decimals, balance=units(balance), allowance=units(allowance), exposed=units(exposed),
                exposed_pct=100*exposed/balance if balance else None, zero_allowance=allowance == 0,
                max_uint256=allowance == 2**256-1, realized_loss=None)


if __name__ == "__main__":
    p = parser(__doc__)
    for field in ("owner", "token", "spender"):
        p.add_argument("--" + field, required=True)
    for field in ("block", "decimals"):
        p.add_argument("--" + field, type=int, required=True)
    run(p, analyze)

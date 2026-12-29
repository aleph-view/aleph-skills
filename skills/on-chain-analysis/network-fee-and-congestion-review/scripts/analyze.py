"""Reconcile Ethereum blocks to transaction receipts and decompose mean execution fees."""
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


def analyze(a, docs):
    n = a.blocks
    check(1 <= n <= 24 and a.first > 0 and len(docs) == 4*n, "Need two equal contiguous block ranges")
    previous, hashes, windows = None, set(), []
    for start in (0, n):
        gas = fee = capacity = failures = count = 0
        types = {}
        for i in range(start, start+n):
            height = a.first+i
            block_doc, receipt_doc = docs[2*i:2*i+2]
            p, d = expect(block_doc, "ethereum.eth_get_block_by_number")
            q, r = expect(receipt_doc, "ethereum.eth_get_block_receipts")
            block = one(d["blocks"])["block"]
            h = word(block["hash"])
            t = quantity(block["timestamp"])
            check(p["block"] == q["block"] == block["number"] == hex(height)
                  and p["full_transactions"] is False and t <= min(utc(x["saved_at"]) for x in (block_doc, receipt_doc))
                  and (previous is None or (word(block["parentHash"]) == previous[0] and t > previous[1])),
                  "Unexpected block number, parent or timestamp")
            previous = h, t
            expected = [word(tx) for tx in block["transactions"]]
            check(len(expected) == len(r["receipts"]), "Missing transaction receipts")
            used = 0
            for item in r["receipts"]:
                row = item["receipt"]
                tx = word(row["transactionHash"])
                index = quantity(row["transactionIndex"])
                check(word(row["blockHash"]) == h and quantity(row["blockNumber"]) == height
                      and index < len(expected) and expected[index] == tx and tx not in hashes
                      and row["status"] in ("0x0", "0x1"), "Orphan, repeated or incomplete transaction")
                hashes.add(tx)
                kind = quantity(row["type"])
                types[kind] = types.get(kind, 0)+1
                units, rate = quantity(row["gasUsed"]), quantity(row["effectiveGasPrice"])
                check(units > 0, "Invalid gas quantity")
                used += units
                fee += units*rate
                failures += row["status"] == "0x0"
                count += 1
            limit = quantity(block["gasLimit"])
            check(used == quantity(block["gasUsed"]) <= limit and limit > 0, "Block gas does not reconcile")
            gas += used
            capacity += limit
        check(count and gas, "No transactions in one range")
        windows.append(dict(first=a.first+start, blocks=n, transactions=count, execution_wei=str(fee),
                            gas=gas, wei_per_gas=fee/gas, gas_per_tx=gas/count, mean_wei=fee/count,
                            utilization_pct=100*gas/capacity, failure_pct=100*failures/count, tx_types=types))
    x, y = windows
    return dict(status="reconciled_execution_gas", windows=windows, mean_change_wei=y["mean_wei"]-x["mean_wei"],
                rate_effect_wei=(y["wei_per_gas"]-x["wei_per_gas"])*x["gas_per_tx"],
                usage_effect_wei=(y["gas_per_tx"]-x["gas_per_tx"])*y["wei_per_gas"],
                utilization_change_pp=y["utilization_pct"]-x["utilization_pct"])


if __name__ == "__main__":
    p = parser(__doc__)
    p.add_argument("--first", type=int, required=True)
    p.add_argument("--blocks", type=int, default=1)
    run(p, analyze)

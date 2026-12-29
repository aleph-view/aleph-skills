"""Separate the peg gap, size-dependent route loss and estimated network gas."""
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


def reconcile_route(groups, source, dest, size, output):
    # Reconcile across split paths and intermediate tokens without assuming hop ordering.
    flow = {}
    check(groups and all(groups), "Missing route legs")
    for group in groups:
        for hop in group:
            origin, target = address(hop["tokenIn"]), address(hop["tokenOut"])
            spent, received = hop["swapAmount"], hop["amountOut"]
            check(origin != target and spent.isdigit() and received.isdigit()
                  and 0 < int(spent) < 2**256 and 0 < int(received) < 2**256, "Invalid hop quantities")
            flow[origin] = flow.get(origin, 0) - int(spent)
            flow[target] = flow.get(target, 0) + int(received)
    check({k: v for k, v in flow.items() if v} == {source: -int(size), dest: int(output)},
          "Route legs do not reconcile to the quoted input and output")


def analyze(a, docs):
    source, dest = unique([address(a.token_in), address(a.token_out)])
    p, prices = expect(docs[0], "market.price.token_prices")
    sizes = [number(s, True) for s in a.sizes.split(",")]
    check(p["id"] == "ethereum" and p["vs_currencies"] == "usd" and p["include_last_updated_at"] is True
          and p["contract_addresses"].lower().split(",") == [source, dest]
          and len(sizes) == 3 and len(docs) == 4 and sorted(set(sizes)) == sizes
          and all(i == i.to_integral_value() for i in sizes) and 0 <= a.in_decimals <= 36
          and 0 <= a.out_decimals <= 36, "Require two Ethereum marks and three increasing integer inputs")
    marks, times = {}, []
    cutoff = utc(a.as_of)
    for r in prices["prices"]:
        key = address(r["token_address"])
        t = whole(r["last_updated_at"])
        check(r["asset_platform_id"] == "ethereum" and r["currency"] == "usd" and key not in marks
              and t <= utc(docs[0]["saved_at"]), "Invalid reference price")
        marks[key] = number(r["price"], True)
        times.append(t)
    check(set(marks) == {source, dest}, "Missing exact input or output price")
    rows = []
    for doc, size in zip(docs[1:], sizes):
        params, data = expect(doc, "onchain:quotes:evm_exact_input", "1.1.0")
        q = one(data["quotes"])
        for leg in (q, params):
            check(leg["network"] == "ethereum" and address(leg["token_in"]) == source
                  and address(leg["token_out"]) == dest and leg["amount_in_raw"] == str(int(size)),
                  "Wrong quote direction, chain or size")
        observed = utc(q["observed_at"])
        extra = q.get("extra_fee")
        l1_fee = q.get("l1_fee_usd")
        disabled = {"feeAmount": "", "chargeFeeBy": "", "isInBps": False, "feeReceiver": ""}
        check(whole(q["provider_timestamp"]) <= observed <= utc(doc["saved_at"]) and q["route"]
              and (extra is None or extra == disabled or number(extra["feeAmount"]) == 0)
              and (l1_fee is None or number(l1_fee) == 0) and q["amount_out_raw"].isdigit(),
              "Unknown route timing, additional fee or raw amount")
        reconcile_route(q["route"], source, dest, size, q["amount_out_raw"])
        times.extend([observed, q["provider_timestamp"]])
        units = size.scaleb(-a.in_decimals)
        gross = number(q["amount_out_raw"], True).scaleb(-a.out_decimals)*marks[dest]
        gas = number(q["gas_usd"])
        market = units*marks[source]
        rows.append(dict(input_units=units, peg_gap_usd=units-market, gross_usd=gross,
                         route_gap_usd=market-gross, gas_usd=gas, after_gas_usd=gross-gas,
                         discount_to_par_bps=10000*(units-gross+gas)/units))
    check(0 <= cutoff-min(times) <= a.max_age and max(times) <= cutoff, "Stale or asynchronous marks")
    return dict(status="indicative_secondary_exit", token_in=source, token_out=dest, marks_usd=marks,
                rows=rows, size_penalty_bps=rows[-1]["discount_to_par_bps"]-rows[0]["discount_to_par_bps"],
                issuer_redemption=None, guaranteed_proceeds=None)


if __name__ == "__main__":
    p = parser(__doc__)
    for name in ("token-in", "token-out", "sizes"):
        p.add_argument("--" + name, required=True)
    for name in ("in-decimals", "out-decimals"):
        p.add_argument("--" + name, type=int, required=True)
    p.add_argument("--max-age", type=int, default=120)
    run(p, analyze)

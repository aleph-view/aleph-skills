"""Compare fixed-size wstETH quotes with the nominal staking conversion at two times."""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, getcontext

getcontext().prec = 100
ZERO = "0x" + "0" * 40


class EvidenceError(ValueError):
    pass


def require(test, why):
    if not test:
        raise EvidenceError(why)


def stamp(v):
    t = datetime.fromisoformat(v)
    require(t.utcoffset() is not None, "Specify a time zone")
    return t.astimezone(timezone.utc).timestamp()


def integer(n, minimum=0):
    require(type(n) is int and n >= minimum, "Invalid count or height")
    return n


def amount(v, positive=False):
    require(type(v) in (str, int, float, Decimal) and len(str(v)) <= 90, "Missing numeric input")
    n = Decimal(str(v))
    require(
        n.is_finite() and -90 <= n.as_tuple().exponent <= 90 and n >= 0 and (not positive or n > 0),
        "Invalid numeric input",
    )
    return n


def unique(items, minimum=1):
    require(
        len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or duplicate key"
    )
    return items


def address(v, zero=False):
    require(
        isinstance(v, str) and re.fullmatch("0x[0-9a-fA-F]{40}", v) and (zero or v != ZERO),
        "Missing or invalid address",
    )
    return v.lower()


def word(v):
    require(re.fullmatch("0x[0-9a-fA-F]{64}", v), "Invalid hash or word")
    return v.lower()


def qty(v):
    require(re.fullmatch("0x(?:0|[1-9a-f][a-f0-9]{0,63})", v), "Invalid RPC quantity")
    return int(v, 16)


def single(rows):
    require(type(rows) is list and len(rows) == 1, "Expected one record")
    return rows[0]


def expect(doc, dataset, version="1.0.0"):
    require(
        doc["dataset_id"] == dataset and doc["dataset_version"] == version, "Unexpected dataset or version"
    )
    return doc["params"], doc["result"]


def call(doc, contract, block, selector, arg="", size=1, chain="ethereum"):
    p, d = expect(doc, chain + ".eth_call")
    tx = p["transaction"]
    if arg != "":
        arg = int(address(arg), 16) if type(arg) is str else integer(arg)
        arg = format(arg, "064x")
    require(
        set(tx) == {"to", "input"}
        and address(tx["to"]) == address(contract)
        and tx["input"].lower() == "0x" + selector + arg
        and qty(p["block"]) == integer(block, 1),
        "Wrong block, contract, function or arguments",
    )
    result = single(d["calls"])["return_data"]
    require(re.fullmatch("0x[0-9a-fA-F]{" + str(64 * size) + "}", result), "Unexpected ABI response length")
    fields = [int(result[j : j + 64], 16) for j in range(2, len(result), 64)]
    return fields[0] if size == 1 else fields


def header(doc, number, chain="ethereum", head_hash=None):
    p, d = expect(doc, chain + ".eth_get_block_by_number")
    r = single(d["blocks"])["block"]
    target = hex(integer(number, 1))
    if head_hash is not None:
        require(
            p["block"] == "latest"
            and word(head_hash) == word(r["hash"])
            and 0 <= stamp(doc["saved_at"]) - qty(r["timestamp"]) <= 30,
            "Unmatched or stale observed head",
        )
    else:
        require(p["block"] == target, "An explicit height is required")
    require(
        r["number"] == target
        and p["full_transactions"] is False
        and qty(r["timestamp"]) <= stamp(doc["saved_at"]),
        "Wrong block or observation time",
    )
    word(r["hash"])
    return r


def strict_pairs(pairs):
    require(len(pairs) == len(dict(pairs)), "Duplicate JSON field")
    return dict(pairs)


def run(analyze):
    p = argparse.ArgumentParser(description=analyze.__doc__, allow_abbrev=False)
    p.add_argument("first", nargs="?", help="Primary saved Aleph document")
    p.add_argument("--add", action="append", default=[], help="Additional ID in the primary directory")
    p.add_argument("--case", required=True, help="Reviewed facts and analysis choices as JSON")
    p.add_argument("--as-of", required=True, help="UTC evidence cutoff with an explicit offset")
    a = p.parse_args()
    try:
        case = json.loads(a.case, object_pairs_hook=strict_pairs, parse_float=Decimal)
        require(type(case) is dict, "Expected a case object")
        cutoff = stamp(a.as_of)
        docs = []
        if a.first:
            from skill_inputs import read_input, data_directory

            docs = [read_input(a.first)] + [read_input(i, directory=data_directory(a.first)) for i in a.add]
            unique([r["result_id"] for r in docs])
        else:
            require(not a.add, "Missing first document")
        for d in docs:
            require(
                re.fullmatch("[a-f0-9]{32}", d["result_id"]) and stamp(d["saved_at"]) <= cutoff,
                "Unidentified or future evidence",
            )
            for layer in (d, d["result"], d["result"].get("meta", {})):
                require(
                    not any(
                        layer.get(k)
                        for k in ("partial", "truncated", "has_more", "next_cursor", "error", "errors")
                    ),
                    "Incomplete response",
                )
        output = analyze(case, docs, cutoff)
        output.update(
            as_of=a.as_of, receipts=[{"id": d["result_id"], "saved_at": d["saved_at"]} for d in docs]
        )
        print(json.dumps(output, allow_nan=False, default=lambda x: format(x, "f")))
    except (
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        ArithmeticError,
        TypeError,
        RecursionError,
        OSError,
    ) as e:
        print(
            json.dumps(
                dict(
                    status="insufficient_evidence",
                    reason=str(e) if isinstance(e, EvidenceError) else "Missing or malformed evidence",
                )
            )
        )
        sys.exit(2)


def anchored(docs, height, chain="ethereum", head_hash=None):
    block = header(docs[0], height, chain, head_hash)
    t = qty(block["timestamp"])
    require(all(stamp(d["saved_at"]) >= t for d in docs), "Receipt predates block")
    return t


WSTETH = "0x7f39c581f595b53c5cb19bd0b3f8da6c935e2ca0"

WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"


def reconcile(q, size):
    flow = Counter()
    require(q["route"] and all(q["route"]), "Missing route")
    for group in q["route"]:
        for r in group:
            a, b = address(r["tokenIn"]), address(r["tokenOut"])
            require(
                a != b
                and r["swapAmount"].isdigit()
                and r["amountOut"].isdigit()
                and min(int(r["swapAmount"]), int(r["amountOut"])) > 0,
                "Invalid route leg",
            )
            flow[a] -= int(r["swapAmount"])
            flow[b] += int(r["amountOut"])
    output = q["amount_out_raw"]
    require(
        output.isdigit()
        and int(output) > 0
        and {k: v for k, v in flow.items() if v} == {WSTETH: -size, WETH: int(output)},
        "Unreconciled output",
    )
    return Decimal(output)


def analyze(c, docs, cutoff):
    """Track the gross discount, separating gas and a hypothetical withdrawal wait."""
    size = integer(c["amount_raw"], 1)
    days = amount(c["wait_days"])
    carry, haircut = [amount(c[k]) for k in ("annual_cost_bps", "haircut_bps")]
    a, b = c["heights"]
    require(
        a < b and size < 2**256 and days <= 365 and carry <= 10000 and haircut < 10000 and len(docs) == 6,
        "Need two increasing snapshots and bounded assumptions",
    )
    heads = c.get("head_hashes", [None, None])
    require(type(heads) is list and len(heads) == 2, "Expected one header binding per observation")
    periods = []
    for i, h in enumerate((a, b)):
        header, conversion, route = docs[3 * i : 3 * i + 3]
        t = anchored([header, conversion], h, head_hash=heads[i])
        nominal = Decimal(call(conversion, WSTETH, h, "bb2952fc", size))
        p, result = expect(route, "onchain:quotes:evm_exact_input", "1.1.0")
        q = single(result["quotes"])
        for r in (q, p):
            require(
                r["network"] == "ethereum"
                and address(r["token_in"]) == WSTETH
                and address(r["token_out"]) == WETH
                and r["amount_in_raw"] == str(size),
                "Wrong route or amount",
            )
        created, seen = integer(q["provider_timestamp"], 1), stamp(q["observed_at"])
        require(
            nominal > 0
            and t <= created <= seen <= stamp(route["saved_at"])
            and seen - t <= 120
            and (not periods or periods[-1]["observed_at"] < t),
            "Stale, overlapping or inconsistent clocks",
        )
        disabled = dict(feeAmount="", chargeFeeBy="", isInBps=False, feeReceiver="")
        fee = q.get("extra_fee")
        require(
            (fee is None or fee == disabled or amount(fee["feeAmount"]) == 0)
            and (q.get("l1_fee_usd") is None or amount(q["l1_fee_usd"]) == 0),
            "Additional fee unresolved",
        )
        out = reconcile(q, size)
        gas = amount(q["gas_usd"]) if q.get("gas_usd") is not None else None
        disc = (nominal - out) * 10000 / nominal
        wait = carry * days / 365
        periods.append(
            dict(
                height=h,
                observed_at=seen,
                quote_time=created,
                steth_raw=nominal,
                weth_raw=out,
                gross_discount_bps=disc,
                estimated_gas_usd=gas,
                wait_cost_bps=wait,
                haircut_bps=haircut,
                exit_shortfall_after_scenario_bps=disc - wait - haircut,
            )
        )
    return dict(
        status="indicative_staking_gap",
        input_raw=size,
        periods=periods,
        wait_days=days,
        token_in=WSTETH,
        token_out=WETH,
        annual_cost_bps=carry,
        discount_change_bps=periods[1]["gross_discount_bps"] - periods[0]["gross_discount_bps"],
        observed_head_hashes=heads,
        finality_verified=None,
        withdrawal_date=None,
        actual_redemption=None,
        guaranteed_proceeds=None,
    )


if __name__ == "__main__":
    run(analyze)

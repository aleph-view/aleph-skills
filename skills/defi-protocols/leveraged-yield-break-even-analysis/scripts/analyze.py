"""Annual simple carry and break-even rates for a finite same-asset lending loop."""

import argparse
import json
import re
import sys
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


def source(v):
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s]+", v), "Give a reviewed public source URL")
    return v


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


def as_address(n, zero=False):
    return address(f"0x{n:040x}", zero)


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


def clock(r, cutoff):
    known = stamp(r["known_by"])
    require(
        known <= cutoff
        and (r.get("published_at") is None or stamp(r["published_at"]) <= known)
        and (r.get("edited_at") is None or stamp(r["published_at"]) <= stamp(r["edited_at"]) <= known),
        "Evidence postdates the cutoff or has conflicting clocks",
    )
    return known


def provenance(row, cutoff):
    source(row["source"])
    clock(row, cutoff)
    return row["source"]


def anchored(docs, height, chain="ethereum", head_hash=None):
    block = header(docs[0], height, chain, head_hash)
    t = qty(block["timestamp"])
    require(all(stamp(d["saved_at"]) >= t for d in docs), "Receipt predates block")
    return t


def analyze(c, docs, cutoff):
    """Stress borrowing and reward loss at one fixed reserve state. No transaction is built."""
    h, token, provider = c["height"], address(c["asset"]), address(c["provider"])
    when = anchored(docs, h)
    ref = provenance(c, cutoff)
    cfg = call(docs[1], provider, h, "3e150141", token, 10)
    if c.get("mode") == "eligibility":
        require(
            len(docs) == 2 and cfg[0] <= 36 and cfg[1] == 0 and 0 <= cfg[2] <= 10000 and cfg[8:] == [1, 0],
            "Only a confirmed zero base LTV can close this check early",
        )
        return dict(
            status="zero_base_ltv",
            asset=token,
            height=h,
            provider=provider,
            source=ref,
            base_ltv_pct=0,
            net_pct=None,
            break_even_borrow_pct=None,
            execution_capacity=None,
        )
    require(c.get("mode", "scenario") == "scenario", "Unsupported analysis mode")
    profile = c["profile"]
    fixed = profile == "AaveV3-always-virtual"
    require(
        len(docs) == (6 if fixed else 7), "Incomplete reserve evidence for the selected accounting profile"
    )
    data = call(docs[2], provider, h, "35ea6a75", token, 12)
    borrow_cap, supply_cap = call(docs[3], provider, h, "46fbe558", token, 2)
    paused = call(docs[4], provider, h, "b55d9904", token)
    accounting_source = None
    if fixed:
        proof = c["accounting"]
        accounting_source = provenance(proof, cutoff)
        require(
            address(proof["provider"]) == provider
            and proof["rule"] == "always-virtual"
            and accounting_source.startswith("https://github.com/aave-dao/aave-v3-origin/blob/")
            and accounting_source.endswith("/docs/3.4/Aave-v3.4-features.md"),
            "Need a deployment with documented mandatory virtual accounting",
        )
        cash = call(docs[5], provider, h, "6fb07f96", token)
    elif profile == "AaveV3-virtual":
        require(call(docs[5], provider, h, "f7e14307", token) == 1, "Virtual accounting not active")
        cash = call(docs[6], provider, h, "6fb07f96", token)
    else:
        require(profile == "AaveV3-cash-at-aToken", "Incompatible reserve accounting")
        a_token = as_address(call(docs[5], provider, h, "d2493b6c", token, 3)[0])
        cash = call(docs[6], token, h, "70a08231", a_token)
    dec, ltv, threshold = cfg[:3]
    require(
        dec <= 36
        and 0 < ltv <= threshold <= 10000
        and cfg[5:7] == [1, 1]
        and cfg[8:] == [1, 0]
        and paused == 0
        and 0 < data[11] <= when
        and data[0] == 0
        and min(data[9:11]) >= 10**27,
        "Inactive, paused, frozen, unbacked or incompatible reserve",
    )
    seed, n = integer(c["seed_raw"], 1), integer(c["loops"], 1)
    fraction = integer(c["reborrow_bps"], 1)
    require(n <= 20 and fraction <= ltv and fraction < 10000, "Invalid loop count or LTV")
    debt, legs = 0, [seed]
    for _ in range(n):
        leg = legs[-1] * fraction // 10000
        require(leg > 0 and leg <= cash + seed, "Rounded away or above cash after deposit")
        legs.append(leg)
        debt += leg
    supplied = sum(legs)
    # Add treasury accrual in underlying units and round upward for the cap screen.
    ray = 10**27
    outstanding = data[2] + (data[1] * data[9] + ray - 1) // ray
    require(
        (not borrow_cap or data[3] + data[4] + debt <= borrow_cap * 10**dec)
        and (not supply_cap or outstanding + supplied <= supply_cap * 10**dec),
        "Reserve cap exceeded",
    )
    lend, borrow = (Decimal(v) / ray for v in data[5:7])
    reward, shock, costs = [
        amount(c[k]) / 10000 for k in ("reward_bps", "borrow_shock_bps", "annual_cost_bps")
    ]
    base = supplied * lend - seed * costs
    earned = supplied * reward

    def pct(raw):
        return 100 * raw / seed

    return dict(
        status="constant_rate_scenario",
        asset=token,
        height=h,
        provider=provider,
        profile=profile,
        accounting_source=accounting_source,
        base_ltv_pct=Decimal(ltv) / 100,
        source=ref,
        updated=data[11],
        legs_raw=legs,
        supply_raw=supplied,
        debt_raw=debt,
        reserve_liquidity_raw=cash,
        exposure_multiple=Decimal(supplied) / seed,
        effective_ltv_pct=Decimal(debt * 100) / supplied,
        threshold_pct=Decimal(threshold) / 100,
        supply_apr_pct=100 * lend,
        borrow_apr_pct=100 * borrow,
        break_even_borrow_pct=100 * (base + earned) / debt,
        zero_reward_break_even_pct=100 * base / debt,
        net_pct=pct(base + earned - debt * borrow),
        no_reward_pct=pct(base - debt * borrow),
        shocked_no_reward_pct=pct(base - debt * (borrow + shock)),
        annual_cost_bps=c["annual_cost_bps"],
        execution_capacity=None,
        realized_apy=None,
    )


if __name__ == "__main__":
    run(analyze)

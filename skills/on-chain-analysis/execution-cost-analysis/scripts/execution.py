"""Prepare pinned Alchemy reads and measure exact-input Uniswap v2/v3 executions."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D, getcontext
import json

from pool_abi import DEPLOYMENTS, SELECTOR
from pool_events import evm_address, signed, words
from pool_requests import ZERO, address, integer, request, word
from skill_inputs import data_directory, read_input

getcontext().prec = 180
QUOTER = {
    "ethereum": "0x61ffe014ba17989e743c5f6cb21bf9697530b21e",
    "arbitrum": "0x61ffe014ba17989e743c5f6cb21bf9697530b21e",
    "base": "0x3d4e44eb1374240ce5f1b871ab261cd16335b76a",
    "avalanche": "0xbe0f5544ec67e9b3b2d979aaa43f18fd87e6257f",
    "bsc": "0x78d78e420da98ad378d7799be8f4af69033eb077",
}


def positive_raw(value):
    if isinstance(value, bool) or not str(value).isascii() or not str(value).isdecimal():
        raise ValueError("Supply an integer amount in raw units.")
    return integer(int(value), 1, 2**256-1)


def scope(value):
    s = dict(value)
    if s["network"] not in QUOTER:
        raise ValueError("Unknown EVM quote network.")
    integer(s["block"], 1, 2**64-1)
    s["token_in"], s["token_out"] = address(s["token_in"]), address(s["token_out"])
    if ZERO in (s["token_in"], s["token_out"]) or s["token_in"] == s["token_out"]:
        raise ValueError("Specify two distinct ERC-20s. Use the wrapped address for native assets.")
    pools = []
    for pool in s["pools"]:
        p = {"address": address(pool["address"]), "version": pool["version"]}
        if p["version"] not in ("v2", "v3") or p["address"] == ZERO:
            raise ValueError("Supply a canonical Uniswap v2 or v3 pool.")
        p["fee"] = 3000 if p["version"] == "v2" else integer(pool["fee"], 1, 999999)
        if "fee" in pool and pool["fee"] != p["fee"]:
            raise ValueError("Canonical v2 pairs charge 30 bps.")
        pools.append(p)
    if not pools or len({p["address"] for p in pools}) != len(pools):
        raise ValueError("Supply distinct candidate pools.")
    s["pools"] = pools
    if "tolerance_bps" in s:
        integer(s["tolerance_bps"], 0, 9999)
    for role, feed in s.get("usd_feeds", {}).items():
        if role not in ("input", "output", "native"):
            raise ValueError("Unknown USD feed role.")
        address(feed["address"])
        integer(feed["max_age_seconds"], 1, 2**32)
    if "tx" in s:
        if "amount_usd" in s:
            raise ValueError("Use the original requested input in raw units for a mined order.")
        s["tx"] = address(s["tx"], 32)
        if "wallet" in s:
            s["wallet"] = address(s["wallet"])
    elif sum(k in s for k in ("amount_raw", "amount_usd")) != 1:
        raise ValueError("Specify exactly one positive exact input, amount_raw or amount_usd.")
    if "amount_raw" in s:
        positive_raw(s["amount_raw"])
    if "amount_usd" in s:
        usd = D(str(s["amount_usd"]))
        if not usd.is_finite() or usd <= 0 or "input" not in s.get("usd_feeds", {}):
            raise ValueError("A USD order needs a positive amount and a verified input/USD feed.")
    return s


def call(s, to, selector, *args):
    data = "0x" + SELECTOR.get(selector, selector) + "".join(word(x) for x in args)
    return request(s, "eth_call", {"transaction": {"to": address(to), "input": data}, "block": hex(s["block"])})


def state_plan(s):
    plan = {"header": request(s, "eth_get_block_by_number", {"block": hex(s["block"]), "full_transactions": False})}
    for side in ("in", "out"):
        plan[side] = call(s, s["token_" + side], "decimals")
    for role, feed in s.get("usd_feeds", {}).items():
        plan[role + "_usd"] = call(s, feed["address"], "latestRoundData")
        plan[role + "_scale"] = call(s, feed["address"], "decimals")
    a, b = sorted((s["token_in"], s["token_out"]))
    for p in s["pools"]:
        pool, v = p["address"], p["version"]
        factory = DEPLOYMENTS[s["network"]][v]
        plan[pool] = call(s, factory, "getPair", a, b) if v == "v2" else call(s, factory, "getPool", a, b, p["fee"])
        if "tx" not in s:
            plan[pool + "_spot"] = call(s, pool, "getReserves" if v == "v2" else "slot0")
    if "tx" in s:
        plan["receipt"] = request(s, "eth_get_transaction_receipt", {"transaction_hash": s["tx"]})
    return plan


def key(dataset, params):
    return dataset, json.dumps(params, sort_keys=True)


def match(plan, docs, strict=True):
    wanted = {key(q["dataset_id"], q["params"]) for q in plan.values()}
    available = {}
    for doc in docs:
        k = key(doc.get("dataset_id"), doc["params"])
        if strict and k not in wanted:
            raise ValueError("Receipt differs from the expected chain, block or call.")
        if k in available and available[k]["result"] != doc["result"]:
            raise ValueError("Conflicting receipts for the same request.")
        available[k] = doc
    return {label: available[k] for label, q in plan.items() if (k := key(q["dataset_id"], q["params"])) in available}


def returned(docs, name, count=1):
    doc = docs.get(name)
    rows = doc["result"]["calls"] if doc else []
    if not rows or rows[0]["return_data"] == "0x":
        return None
    row, = rows
    return words(row["return_data"], count)


def context(s, docs):
    if "header" not in docs or not docs["header"]["result"]["blocks"]:
        raise ValueError("The pinned block header is unavailable.")
    row, = docs["header"]["result"]["blocks"]
    header = row["block"]
    if int(header["number"], 16) != s["block"]:
        raise ValueError("Unexpected block header.")
    address(header["hash"], 32)
    stamp = int(header["timestamp"], 16)
    decimals = [integer(v[0], 0, 255) if (v := returned(docs, k)) else None for k in ("in", "out")]
    if None in decimals and "tx" not in s:
        raise ValueError("Token decimals unavailable at the pinned block.")
    prices = {}
    for role, feed in s.get("usd_feeds", {}).items():
        rd, fd = returned(docs, role + "_usd", 5), returned(docs, role + "_scale")
        if rd and fd and fd[0] <= 255 and rd[0] and rd[4] >= rd[0] and signed(rd[1]) > 0 and 0 < rd[3] <= stamp and stamp - rd[3] <= feed["max_age_seconds"]:
            prices[role] = dict(usd=D(rd[1]).scaleb(-fd[0]), updated_at=rd[3], feed=feed["address"])
    return header, decimals, prices


def order_size(s, decimals, prices):
    if "amount_raw" in s:
        return positive_raw(s["amount_raw"])
    if "input" not in prices:
        raise ValueError("USD size unavailable: no fresh, positive input/USD round at this block.")
    return positive_raw(int((D(str(s["amount_usd"])) / prices["input"]["usd"]).scaleb(decimals[0])))


def quote_plan(s, raw):
    return {p["address"] + "_quote": call(s, QUOTER[s["network"]], "c6a5026a", s["token_in"], s["token_out"], raw, p["fee"], 0)
            for p in s["pools"] if p["version"] == "v3"}


def verified(s, docs, p):
    row = returned(docs, p["address"])
    return bool(row and evm_address(row[0]) == p["address"])


def one_quote(s, docs, p, raw, decimals):
    pool = p["address"]
    v2 = p["version"] == "v2"
    result = dict(pool=pool, version=p["version"], fee_bps=D(p["fee"])/100)
    state = returned(docs, pool + "_spot", 3 if v2 else 7)
    q = None if v2 else returned(docs, pool + "_quote", 4)
    if not verified(s, docs, p):
        return dict(result, gap="Canonical factory identity unavailable or different.")
    if not state or not state[0] or (v2 and not state[1]) or (not v2 and not q):
        return dict(result, gap="Pool state or sized quote unavailable.")
    forward = s["token_in"] < s["token_out"]
    if v2:
        a, b = state[:2] if forward else state[:2][::-1]
        if a + raw >= 2**112:
            return dict(result, gap="Input would exceed the v2 reserve limit.")
        mid_raw = D(b) / a
        out = raw * 997 * b // (a * 1000 + raw * 997)
    else:
        if raw >= 2**255 or q[1] in (4295128740, 1461446703485210103287273052203988822378723970341):
            return dict(result, gap="Full input consumption unverified at the v3 price boundary.")
        mid_raw = (D(state[0])/2**96)**2
        if not forward:
            mid_raw = 1/mid_raw
        out = q[0]
    if not out:
        return dict(result, gap="No positive output for this size.")
    ideal = raw * mid_raw
    fee_fraction = D(p["fee"])/1000000
    after_fee = ideal * (1-fee_fraction)
    result.update(amount_out_raw=str(out), expected_out=D(out).scaleb(-decimals[1]),
                  mid_out_per_in=mid_raw.scaleb(decimals[0]-decimals[1]),
                  effective_out_per_in=(D(out)/raw).scaleb(decimals[0]-decimals[1]),
                  modeled_pool_fee_input=(D(raw)*fee_fraction).scaleb(-decimals[0]),
                  fee_inclusive_shortfall_bps=(1-D(out)/ideal)*10000,
                  size_impact_bps=(1-D(out)/after_fee)*10000)
    if not v2:
        protocol_config = state[5] & 15 if forward else state[5] >> 4
        if protocol_config == 0 or 4 <= protocol_config <= 10:
            result["protocol_share_of_pool_fee"] = "0" if protocol_config == 0 else f"1/{protocol_config}"
    if "tolerance_bps" in s:
        result["minimum_out_raw"] = str(out * (10000-s["tolerance_bps"])//10000)
    return result


def analyze(s, receipts, stage):
    base = state_plan(s)
    if stage == "state":
        return base
    if stage == "quotes" and "tx" not in s and "amount_raw" in s:
        return quote_plan(s, positive_raw(s["amount_raw"]))
    docs = match(base, receipts, strict="tx" in s or stage == "quotes")
    header, decimals, prices = context(s, docs)
    common = dict(network=s["network"], block=s["block"], block_hash=header["hash"],
                  block_utc=datetime.fromtimestamp(int(header["timestamp"],16), timezone.utc).isoformat(),
                  token_in=s["token_in"], token_out=s["token_out"], decimals=decimals,
                  usd_prices=prices, actual_slippage_bps=None, evidence=[r.get("result_id") for r in receipts])
    if "tx" in s:
        if stage:
            raise ValueError("Receipt review uses the state stage only.")
        from settlement import review
        return common | review(s, docs, header, decimals, prices)
    raw = order_size(s, decimals, prices)
    quotes = quote_plan(s, raw)
    if stage == "quotes":
        return quotes
    docs = match({**base, **quotes}, receipts)
    routes = [one_quote(s, docs, p, raw, decimals) for p in s["pools"]]
    for r in routes:
        if "expected_out" in r and {"input", "output"} <= prices.keys():
            r["oracle_value_shortfall_usd"] = (D(raw).scaleb(-decimals[0])*prices["input"]["usd"]
                                              - r["expected_out"]*prices["output"]["usd"])
    eligible = sorted((r for r in routes if "amount_out_raw" in r), key=lambda r: -int(r["amount_out_raw"]))
    return dict(common, mode="pinned_pool_quote", amount_in_raw=str(raw), amount_in=D(raw).scaleb(-decimals[0]),
                routes=routes, ranked_pools_by_output=[r["pool"] for r in eligible],
                ordering_basis="Pool output before network and external fees", requested_usd=s.get("amount_usd"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", nargs="?")
    parser.add_argument("--scope", required=True, type=json.loads)
    parser.add_argument("--prepare", choices=["state", "quotes"])
    parser.add_argument("--receipt-ids", type=json.loads, default=[])
    args = parser.parse_args()
    docs = []
    if args.primary:
        docs = [read_input(args.primary), *(read_input(i, data_directory(args.primary)) for i in args.receipt_ids)]
    output = analyze(scope(args.scope), docs, args.prepare)
    print(json.dumps(output, default=lambda n: format(n, "f")))

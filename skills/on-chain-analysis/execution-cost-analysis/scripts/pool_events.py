"""Decode canonical pool events and reconcile token movement over the observed interval."""
import re
from pool_abi import EVENTS
from pool_requests import address

MODULUS = 1 << 256


def signed(value):
    return value - MODULUS if value >= MODULUS // 2 else value


def words(data, count):
    if not isinstance(data, str) or not re.fullmatch(r"0x(?:[0-9a-fA-F]{64}){%d}" % count, data):
        raise ValueError("Unexpected ABI response or log data length.")
    return [int(data[i:i+64], 16) for i in range(2, len(data), 64)]


def topic_value(topic):
    return int(address(topic, 32), 16)


def evm_address(n):
    if n >= 1 << 160:
        raise ValueError("Invalid ABI address.")
    return f"0x{n:040x}"


def parse_log(raw, q):
    filt = q["params"]["filter"]
    topics = [address(t, 32) for t in raw["topics"]]
    block, index = int(raw["blockNumber"], 16), int(raw["logIndex"], 16)
    if (raw.get("removed") is not False or address(raw["address"]) != filt["address"]
            or not int(filt["fromBlock"], 16) <= block <= int(filt["toBlock"], 16)
            or index < 0 or len(topics) < len(filt["topics"])):
        raise ValueError("Unexpected removed, off-pool or out-of-range log.")
    for actual, expected in zip(topics, filt["topics"]):
        if actual not in (expected if isinstance(expected, list) else [expected]):
            raise ValueError("Event topics do not match the requested filter.")
    return dict(block=block, index=index, block_hash=address(raw["blockHash"], 32),
                tx=address(raw["transactionHash"], 32)), topics


def decode(v, raw, q):
    e, topics = parse_log(raw, q)
    kind = EVENTS[v][topics[0]]
    sizes = {"v2":{"Mint":(2,2),"Burn":(3,2),"Swap":(3,4)},
             "v3":{"Mint":(4,4),"Burn":(4,3),"Collect":(4,3),"Swap":(3,5),"Flash":(3,4),"CollectProtocol":(3,2)},
             "v4":{"ModifyLiquidity":(3,4),"Swap":(3,6)}}
    topic_count, size = sizes[v][kind]
    if len(topics) != topic_count:
        raise ValueError("Unexpected number of indexed event fields.")
    w = words(raw["data"], size)
    e["kind"] = kind
    if v == "v4":
        if kind == "ModifyLiquidity":
            e.update(lower=signed(w[0]), upper=signed(w[1]), liquidity_delta=str(signed(w[2])),
                     owner=evm_address(topic_value(topics[2])), salt=f"0x{w[3]:064x}")
        elif kind == "Swap":
            # v4 event deltas use the swapper's perspective.
            e["sqrt_price_x96"] = str(w[2])
            e["swap_pool_delta_raw"] = [str(-signed(w[0])), str(-signed(w[1]))]
        return e
    if v == "v3" and kind in ("Mint", "Burn", "Collect"):
        e.update(owner=evm_address(topic_value(topics[1])), lower=signed(topic_value(topics[2])),
                 upper=signed(topic_value(topics[3])))
        if kind != "Collect":
            e["liquidity_delta"] = str(w[-3] if kind == "Mint" else -w[-3])
    if kind == "Swap":
        amounts = [w[0]-w[2], w[1]-w[3]] if v == "v2" else [signed(w[0]), signed(w[1])]
    else:
        amounts = w[-2:]
    if kind == "Collect":
        e["recipient"] = evm_address(w[0])
    elif v == "v2" and kind == "Burn":
        e["recipient"] = evm_address(topic_value(topics[2]))
    e["amounts_raw"] = list(map(str, amounts))
    return e


def flows(v, events):
    totals = {k:[0,0] for k in ("added","removed","collected","swap","flash","protocol")}
    counts = {"adds":0, "removals":0}
    modified = []
    for e in events:
        k = e["kind"]
        if k in ("Mint", "Burn", "ModifyLiquidity"):
            delta = int(e.get("liquidity_delta", 1 if k == "Mint" else -1))
            if delta:
                counts["adds" if delta > 0 else "removals"] += 1
                modified.append(e)
        if v == "v4":
            continue
        key = {"Mint":"added", "Burn":"removed", "Collect":"collected", "Swap":"swap",
               "Flash":"flash", "CollectProtocol":"protocol"}[k]
        for i, amount in enumerate(e["amounts_raw"]):
            totals[key][i] += int(amount)
        if k == "Collect" and any(int(n) for n in e["amounts_raw"]):
            modified.append(e)
    out = dict(counts=counts, position_events=modified)
    if v != "v4":
        def net(share):
            return [str(totals["added"][i] - totals[share][i]) for i in range(2)]
        cash = net("removed" if v == "v2" else "collected")
        out.update(gross_add_raw=list(map(str,totals["added"])), gross_remove_raw=list(map(str,totals["removed"])),
                   net_lp_principal_raw=net("removed"), net_lp_cash_raw=cash,
                   collected_raw=list(map(str,totals["collected"])), swap_net_raw=list(map(str,totals["swap"])),
                   flash_net_raw=list(map(str,totals["flash"])), protocol_out_raw=list(map(str,totals["protocol"])),
                   accounted_change_raw=[str(int(cash[i])+totals["swap"][i]+totals["flash"][i]-totals["protocol"][i]) for i in range(2)])
    return out

"""Prepare canonical historical state and log reads for one verified Uniswap pool."""
import re
from pool_abi import DEPLOYMENTS, EVENTS, INITIALIZE, SELECTOR

ZERO = "0x" + "00" * 20


def address(value, size=20):
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{%d}" % (2 * size), value):
        raise ValueError(f"Expected a {size}-byte hex address or identifier.")
    return value.lower()


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Expected an integer in [{low}, {high}].")
    return value


def word(value):
    return f"{int(value, 16) if isinstance(value, str) else value:064x}"


OPTIMISM_MANAGER = "0x9a13f98cb987694c9f086b1f5eb990eea8264ec3"


def normalize(scope, lp_only=False):
    s = dict(scope)
    s["network"] = {"eth":"ethereum", "avax":"avalanche", "op":"optimism"}.get(s["network"], s["network"])
    version = s["version"]
    optimism_lp = lp_only and s["network"] == "optimism" and version == "v4"
    if (s["network"] not in DEPLOYMENTS and not optimism_lp) or version not in EVENTS:
        raise ValueError("Use a supported Uniswap v2, v3 or v4 deployment on Ethereum, Base, Arbitrum, BSC or Avalanche.")
    s["pool"] = address(s["pool"], 32 if version == "v4" else 20)
    a = integer(s["reference_block"], 0, 2**64-2)
    integer(s["target_block"], a+1, 2**64-1)
    if lp_only:
        return s
    for k in ("token", "token0", "token1"):
        s[k] = address(s[k])
    if s["token0"] >= s["token1"] or s["token"] not in (s["token0"], s["token1"]) or (s["token0"] == ZERO and version != "v4"):
        raise ValueError("Check ordered pool currencies and the target token side.")
    if version != "v2":
        integer(s["fee"], 0, 2**24-1)
    if version == "v4":
        integer(s["initialization_block"], 1, a)
        integer(s["tick_spacing"], 1, 32767)
        s["hooks"] = address(s["hooks"])
    feeds = {}
    for token, feed in s.get("usd_feeds", {}).items():
        token = address(token)
        if token not in (s["token0"], s["token1"]):
            raise ValueError("USD feed must belong to a pool currency.")
        feeds[token] = dict(address=address(feed["address"]), max_age_seconds=integer(feed["max_age_seconds"], 1, 2**32))
    s["usd_feeds"] = feeds
    return s


def request(s, method, params):
    return dict(method="rest", dataset_id=f"{s['network']}.{method}", params=params, as_file=True)


def log_request(s, start, end, initialization=False, lp_only=False):
    if initialization:
        start = end = s["initialization_block"]
    else:
        integer(start, s["reference_block"]+1, s["target_block"])
        integer(end, start, s["target_block"])
    v = s["version"]
    signatures = [topic for topic, name in EVENTS[v].items()
                  if not lp_only or name in ("Mint", "Burn", "Collect", "ModifyLiquidity")]
    topics = [INITIALIZE] if initialization else [signatures]
    contract = s["pool"]
    if v == "v4":
        contract = OPTIMISM_MANAGER if s["network"] == "optimism" else DEPLOYMENTS[s["network"]]["manager"]
        topics.append(s["pool"])
    return request(s, "eth_get_logs", {"filter": dict(address=contract, fromBlock=hex(start), toBlock=hex(end), topics=topics)})


def prepare(s, reserves_only=False):
    a, b = s["reference_block"], s["target_block"]
    v, pool = s["version"], s["pool"]
    contracts = DEPLOYMENTS[s["network"]]
    t0, t1 = s["token0"], s["token1"]

    def call(to, block, method, *args):
        data = "0x" + SELECTOR[method] + "".join(word(arg) for arg in args)
        return request(s, "eth_call", dict(transaction={"to":to, "input":data}, block=hex(block)))

    if v == "v4":
        identity = log_request(s, a, a, initialization=True)
    elif v == "v3":
        identity = call(contracts[v], a, "getPool", t0, t1, s["fee"])
    else:
        identity = call(contracts[v], a, "getPair", t0, t1)
    plan = {"identity":identity}
    for label, block in (("reference", a), ("target", b)):
        calls = {"header":request(s, "eth_get_block_by_number", dict(block=hex(block), full_transactions=False))}
        for i, token in enumerate((t0, t1)):
            if token != ZERO:
                calls[f"decimals{i}"] = call(token, block, "decimals")
            if feed := s["usd_feeds"].get(token):
                calls[f"price{i}"] = call(feed["address"], block, "latestRoundData")
                calls[f"price_decimals{i}"] = call(feed["address"], block, "decimals")
        if v == "v2":
            calls["reserves"] = call(pool, block, "getReserves")
        elif v == "v3":
            calls.update(balance0=call(t0, block, "balanceOf", pool), balance1=call(t1, block, "balanceOf", pool))
            if not reserves_only:
                calls.update(slot=call(pool, block, "slot0"), liquidity=call(pool, block, "liquidity"),
                             spacing=call(pool, block, "tickSpacing"))
        else:
            calls["reserves"] = call(contracts["lens"], block, "getPoolTVL", contracts["manager"], t0, t1,
                                     s["fee"], s["tick_spacing"], s["hooks"])
            if not reserves_only:
                calls.update(slot=call(contracts["view"], block, "getSlot0", pool),
                             liquidity=call(contracts["view"], block, "getLiquidity", pool))
        plan.update({f"{label}.{k}":v for k,v in calls.items()})
    if not reserves_only:
        plan["events"] = log_request(s, a+1, b)
    return plan

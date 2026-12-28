"""Compare priced swap legs for a specified public address over one bounded trade page."""
import argparse
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re

from skill_inputs import read_input


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stamp(value):
    if type(value) is int:
        return value
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.utcoffset() is not None, "Missing time zone")
    return dt.timestamp()


def account(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value),
            "Use a full EVM address")
    return value.lower()


def amount(x):
    if x is None:
        return None
    require(type(x) in (int, float, str), "Unexpected trade value")
    try:
        n = Decimal(str(x))
    except InvalidOperation as exc:
        raise ValueError("Invalid USD value") from exc
    require(n.is_finite() and n >= 0, "Invalid USD value")
    return n


def track(arg, address, network, start, end):
    doc = read_input(arg, dataset="onchain:wallets:trades")
    p, data = doc["params"], doc["result"]
    require(doc["result_id"] and not any(x.get(k) for x in (doc, data)
             for k in ("error", "errors", "partial", "truncated")) and
            doc.get("full_result_included") is not False, "Use a complete saved trade page")
    address = account(address)
    require(network == p["network"] and address == account(p["address"]), "Wallet or network mismatch")
    require(0 < start < end <= stamp(doc["saved_at"]) and end-start <= 30*86400 and
            stamp(p["from"]) == start and stamp(p["to"]) == end, "Check the requested UTC interval")
    require(not p.get("include_anomalous"), "Exclude anomalous trades")
    trades = data["trades"]
    cap = p.get("per_page", 100)
    require(type(cap) is int and isinstance(trades, list) and len(trades) <= cap and 1 <= cap <= 300,
            "Invalid page size")
    groups, seen, hashes = {}, set(), set()
    outside = unattributed = anomalous = undated = 0
    for row in trades:
        rid = row.get("resource_id")
        require(isinstance(rid, str) and rid.strip() and rid not in seen, "Missing or duplicate event key")
        seen.add(rid)
        if row.get("is_anomalous") is not False:
            anomalous += 1
            continue
        if row.get("block_timestamp") is None:
            undated += 1
            continue
        if not start <= stamp(row["block_timestamp"]) < end:
            outside += 1
            continue
        if not row.get("tx_from_address") or account(row["tx_from_address"]) != address:
            unattributed += 1
            continue
        tx = row.get("tx_hash")
        require(isinstance(tx, str) and re.fullmatch(r"0x[0-9a-fA-F]{64}", tx), "Invalid transaction hash")
        hashes.add(tx.lower())
        sold, bought = account(row.get("from_token_address")), account(row.get("to_token_address"))
        require(sold != bought, "Ambiguous trade pair")
        usd = amount(row.get("volume_in_usd"))
        for token, side in ((sold, "sold"), (bought, "bought")):
            item = groups.setdefault(token, dict(token=token, events=0, unpriced=0,
                                                 bought=Decimal(0), sold=Decimal(0)))
            item["events"] += 1
            if usd is None:
                item["unpriced"] += 1
            else:
                item[side] += usd
    for item in groups.values():
        item["net_usd"] = None if item["unpriced"] else item["bought"] - item["sold"]
    eligible = sorted((v for v in groups.values() if v["net_usd"] is not None and v["net_usd"] > 0),
                      key=lambda v: (-v["net_usd"], v["token"]))
    context = data.get("context")
    terminal = (isinstance(context, list) and len(context) == 1 and
                "next_cursor" in context[0] and context[0]["next_cursor"] is None)
    initial_cursor = bool(p.get("cursor"))
    return dict(receipt=doc["result_id"], network=network, wallet=address, start=start, end=end,
                rows=len(trades), reported_token_filter=p.get("token"), terminal_page=terminal,
                starts_after_cursor=initial_cursor, single_page_span=terminal and not initial_cursor,
                missing_time=undated, anomalous_or_unknown=anomalous, outside_interval=outside,
                unverified_sender=unattributed, distinct_hashes=len(hashes),
                contracts=list(groups.values()), net_buy_order=[v["token"] for v in eligible])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arg")
    parser.add_argument("--address", required=True)
    parser.add_argument("--network", required=True, choices=["eth", "base", "bsc", "arbitrum"])
    parser.add_argument("--start", required=True, type=int)
    parser.add_argument("--end", required=True, type=int)
    print(json.dumps(track(**vars(parser.parse_args())), default=str, allow_nan=False))

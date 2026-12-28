"""Compute first-page trading venue shares or pool principal flows from named snapshots."""
import argparse
from decimal import Decimal, localcontext
import json

from skill_inputs import canonical_dataset_id, read_input


def number(value):
    if value is None:
        return None
    n = Decimal(str(value))
    if not n.is_finite() or n < 0:
        raise ValueError("Expected a finite nonnegative amount.")
    return n


def venue_ranking(doc):
    params = doc["params"]
    if params.get("page", 1) != 1 or params.get("sort") != "h24_volume_usd_desc":
        raise ValueError("Supply page 1 sorted by h24_volume_usd_desc.")
    pools = {}
    for row in doc["result"]["pools"]:
        address = row.get("address")
        if not address:
            raise ValueError("A pool identifier is missing.")
        key = address.lower() if address.startswith("0x") else address
        dex = (((row.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id")
        pool = {"pool": key, "name": row.get("name"), "dex": dex,
                "volume_usd_24h": number((row.get("volume_usd") or {}).get("h24")),
                "reserves_usd": number(row.get("reserve_in_usd"))}
        if key in pools and pool != pools[key]:
            raise ValueError(f"Conflicting rows for pool {key}.")
        pools[key] = pool
    known = sorted((p for p in pools.values() if p["volume_usd_24h"] is not None),
                   key=lambda p: (-p["volume_usd_24h"], p["pool"]))
    missing = [p for p in pools.values() if p["volume_usd_24h"] is None]
    total = None if missing else sum((p["volume_usd_24h"] for p in known), Decimal(0))
    previous_volume = None
    for i, pool in enumerate(known, 1):
        volume = pool["volume_usd_24h"]
        if volume != previous_volume:
            rank = i
        pool["rank"] = rank
        pool["page_share_pct"] = round(100 * volume / total, 6) if total else None
        previous_volume = volume
    for pool in missing:
        pool.update(rank=None, page_share_pct=None)
    leading_volume = sum((p["volume_usd_24h"] for p in known[:3]), Decimal(0))
    return {"pool_count": len(pools), "pools_missing_volume": len(missing), "page_volume_usd_24h": total,
            "top3_page_share_pct": round(100 * leading_volume / total, 6) if total else None,
            "pools": known + missing}


def principal_flows(doc, decimals, complete):
    if decimals is None or any(d < 0 or d > 255 for d in decimals):
        raise ValueError("Supply --decimals in verified contract token0/token1 or on-chain base/quote order.")
    separate_initial = (doc["params"]["network"], doc["params"]["dex"]) == ("solana", "pumpswap")
    actions = ("add", "remove", "initial") if separate_initial else ("add", "remove")
    grouped = {}
    for row in doc["result"]["actions"]:
        action = row["action"]
        if action not in actions or action in grouped:
            raise ValueError("Unexpected or duplicate action in this pool summary.")
        if type(row["event_count"]) is not int or row["event_count"] < 1:
            raise ValueError("Expected a positive count for each observed action.")
        grouped[action] = row
    counts = {a: grouped[a]["event_count"] if a in grouped else (0 if complete else None) for a in actions}
    assets = []
    for i, scale in enumerate(decimals):
        quantities = {}
        for action in actions:
            raw = grouped[action][f"amount{i}_raw"] if action in grouped else (0 if complete else None)
            if raw is not None and not (str(raw).isascii() and str(raw).isdigit()):
                raise ValueError("Expected unsigned integer token atoms or null.")
            quantities[action] = Decimal(str(raw)).scaleb(-scale) if raw is not None else None
        net = None
        if complete and quantities["add"] is not None and quantities["remove"] is not None:
            net = quantities["add"] - quantities["remove"]
        quantities["net"] = net
        if separate_initial:
            initial = quantities["initial"]
            quantities["net_including_initial"] = net + initial if net is not None and initial is not None else None
        assets.append(quantities)
    return {"complete": complete, "counts": counts, "assets_in_onchain_order": assets,
            "initial_funding": "separate" if separate_initial else "included in Mint if in window"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot")
    parser.add_argument("--decimals", type=int, nargs=2)
    parser.add_argument("--complete", action="store_true", help="Both event directions cover the full window.")
    args = parser.parse_args()
    doc = read_input(args.snapshot)
    dataset = canonical_dataset_id(doc["dataset_id"])
    with localcontext() as context:
        context.prec = 100
        if dataset == "onchain:pools:top_by_token":
            report = venue_ranking(doc)
        elif dataset == "dex.pool.lp_flows":
            report = principal_flows(doc, args.decimals, args.complete)
        else:
            raise ValueError("Expected top_by_token or dex.pool.lp_flows.")
    print(json.dumps({"result_id": doc["result_id"], "saved_at": doc.get("saved_at"),
                      "params": doc["params"], **report}, default=lambda d: format(d, "f")))


if __name__ == "__main__":
    main()

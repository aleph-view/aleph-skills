"""Measure trading changes across DEXs in one fixed network pool sample."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import json
import re
import sys

from skill_inputs import read_input


def check(ok, message):
    if not ok:
        raise ValueError(message)


def instant(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Specify a timezone")
    return stamp.astimezone(timezone.utc)


def amount(value):
    check(type(value) in (str, float, int) and re.fullmatch(r"\d{1,50}(?:\.\d{1,40})?", str(value)),
          "Use finite nonnegative USD amounts")
    return Decimal(str(value))


def label(value):
    check(isinstance(value, str) and value.strip() == value and value.isprintable() and value,
          "Invalid identifier")
    return value


def canonical(address):
    return address.lower() if re.fullmatch(r"0x[0-9A-Fa-f]{40}", address) else address


def pct(value, base):
    return format(value * 100 / base, ".8f") if base else None


def receipt(path, dataset, as_of):
    doc = read_input(path, dataset=dataset)
    check(re.fullmatch("[0-9a-f]{32}", doc["result_id"]), "Use a saved result")
    check(instant(doc["saved_at"]) <= instant(as_of), "Receipt saved after the requested cutoff")
    check(not any(section.get(k) for section in (doc, doc["result"])
                  for k in ("partial", "truncated", "error")), "Incomplete receipt")
    return doc


def pool(row, chain):
    address = label(row["address"])
    check(row["resource_type"] == "pool" and row["resource_id"] == chain + "_" + address,
          "Conflicting network or pool identifier")
    links = row["relationships"]
    if "network" in links:
        check(links["network"]["data"]["id"] == chain, "Mismatched pool network")
    dex = links["dex"]["data"]
    check(dex["type"] == "dex", "Expected a DEX identifier")
    tokens = []
    for side in ("base_token", "quote_token"):
        token = links[side]["data"]
        prefix = chain + "_"
        check(token["type"] == "token" and token["id"].startswith(prefix), "Mismatched token network")
        tokens.append(canonical(label(token["id"][len(prefix):])))
    check(tokens[0] != tokens[1], "Ambiguous token pair")
    return canonical(address), label(dex["id"])


def compare(earlier, latest):
    return dict(earlier_usd=str(earlier), latest_usd=str(latest), change_usd=str(latest-earlier),
                change_pct=pct(latest-earlier, earlier))


def volumes(row, minutes):
    # Both cumulative observations refer to the same pool on the same page.
    short, long = ("m30", "h1") if minutes == 30 else ("m15", "m30")
    volume = row.get("volume_usd")
    if not volume or volume.get(short) is None or volume.get(long) is None:
        return None
    latest, total = amount(volume[short]), amount(volume[long])
    check(total >= latest, "Rolling windows are inconsistent")
    return total - latest, latest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--network", required=True)
    parser.add_argument("--duration", required=True, choices=("5m", "1h", "6h", "24h"))
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--minutes", type=int, choices=(15, 30), default=30)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    doc = receipt(args.receipt, "onchain:new_trending_pools:trending_pools", args.as_of)
    params = doc["params"]
    check(params["network"] == label(args.network) and params.get("duration", "24h") == args.duration
          and type(params.get("page", 1)) is int and params.get("page", 1) == args.page > 0,
          "Wrong network, ranking duration or page")
    rows = doc["result"]["pools"]
    check(isinstance(rows, list) and rows and doc.get("row_count", len(rows)) == len(rows), "Empty or incomplete page")
    saved = instant(doc["saved_at"])
    threshold = saved - timedelta(minutes=2 * args.minutes)
    seen, groups, excluded = set(), {}, []
    for i, row in enumerate(rows):
        address, dex = pool(row, args.network)
        check(address not in seen, "Duplicate network and pool")
        seen.add(address)
        born = instant(row["pool_created_at"]) if row.get("pool_created_at") else None
        check(not born or born <= saved, "Pool created after receipt")
        if not born or born > threshold:
            excluded.append(dict(index=i, reason="unknown_or_short_age"))
            continue
        pair = volumes(row, args.minutes)
        if pair is None:
            excluded.append(dict(index=i, reason="missing_volume"))
            continue
        data = groups.setdefault(dex, dict(earlier=Decimal(0), latest=Decimal(0), indexes=[]))
        data["earlier"] += pair[0]
        data["latest"] += pair[1]
        data["indexes"].append(i)
    check(len(groups) >= 2, "Need at least two matched DEX identifiers")
    earlier = sum(g["earlier"] for g in groups.values())
    latest = sum(g["latest"] for g in groups.values())
    check(earlier > 0, "The earlier window has no measurable leader")
    changes, leaders = [], []
    peak = max(g["earlier"] for g in groups.values())
    for dex, g in groups.items():
        first, second = g["earlier"], g["latest"]
        changes.append(dict(dex=dex, indexes=g["indexes"], earlier_share_pct=pct(first, earlier),
                            latest_share_pct=pct(second, latest), **compare(first, second)))
        if first == peak:
            remaining = (latest-second) - (earlier-first)
            leaders.append(dict(excluded_dex=dex, **compare(earlier-first, latest-second),
                                direction_persisted=(latest-earlier)*remaining > 0 if latest != earlier else None))
    return dict(status="matched_dex_sample", network=args.network, receipt=doc["result_id"],
                saved_at=doc["saved_at"], as_of=args.as_of, trending_duration=args.duration, page=args.page,
                minutes_per_window=args.minutes, pool_count=len(rows), matched_pools=len(rows)-len(excluded),
                excluded=excluded, total=compare(earlier, latest), by_dex=changes,
                without_earlier_leader=leaders, chain_wide_tvl_usd=None, source_window_end=None)


if __name__ == "__main__":
    try:
        with localcontext() as context:
            context.prec = 100
            print(json.dumps(main(), allow_nan=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ArithmeticError, RecursionError) as error:
        reason = str(error) if type(error) is ValueError else "Missing or malformed evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

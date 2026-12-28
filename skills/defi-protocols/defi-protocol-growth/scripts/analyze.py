"""Separate changes in trade count and average size within one DEX pool sample."""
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


def executions(row, minutes):
    short, long = ("m30", "h1") if minutes == 30 else ("m15", "m30")
    activity = row.get("transactions")
    if not activity or not activity.get(short) or not activity.get(long):
        return None
    first, last = 0, 0
    for side in ("buys", "sells"):
        small, large = activity[short].get(side), activity[long].get(side)
        if small is None or large is None:
            return None
        check(type(small) is int and type(large) is int and 0 <= small <= large < 10**30,
              "Invalid or inconsistent rolling execution counts")
        first += large - small
        last += small
    return first, last


def fixed(value):
    return format(value, ".8f")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--network", required=True)
    parser.add_argument("--dex", required=True)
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
    venue = label(args.dex)
    rows = doc["result"]["pools"]
    check(isinstance(rows, list) and rows and doc.get("row_count", len(rows)) == len(rows),
          "Empty or incomplete page")
    saved = instant(doc["saved_at"])
    threshold = saved - timedelta(minutes=2 * args.minutes)
    seen, matched, excluded, other = set(), {}, [], []
    for i, row in enumerate(rows):
        address, dex = pool(row, args.network)
        check(address not in seen, "Duplicate pool address")
        seen.add(address)
        if dex != venue:
            other.append(i)
            continue
        born = instant(row["pool_created_at"]) if row.get("pool_created_at") else None
        check(not born or born <= saved, "Pool created after receipt")
        if not born or born > threshold:
            excluded.append(dict(index=i, reason="unknown_or_short_age"))
            continue
        usd, counts = volumes(row, args.minutes), executions(row, args.minutes)
        if usd is None or counts is None:
            excluded.append(dict(index=i, reason="incomplete_activity"))
            continue
        check(all(n or v == 0 for v, n in zip(usd, counts)), "Volume without an execution")
        matched[i] = (*usd, *counts)
    check(len(matched) >= 2, "Need at least two matched pools of one DEX")
    earlier, latest, n0, n1 = map(sum, zip(*matched.values()))
    check(n0 > 0 and n1 > 0 and earlier > 0, "Insufficient activity for size attribution")
    size0, size1 = earlier/n0, latest/n1
    count_effect = (n1-n0) * size0
    size_effect = latest - n1*size0
    effects = dict(earlier_executions=n0, latest_executions=n1, execution_change_pct=pct(n1-n0, n0),
                   earlier_mean_usd=fixed(size0), latest_mean_usd=fixed(size1),
                   count_effect_usd=fixed(count_effect), size_and_mix_effect_usd=fixed(size_effect))
    change = latest-earlier
    by_pool = {i: last-first for i, (first, last, _, _) in matched.items()}
    gains = sum((v for v in by_pool.values() if v > 0), Decimal(0))
    losses = sum((-v for v in by_pool.values() if v < 0), Decimal(0))
    check(gains - losses == change, "Unreconciled volume attribution")
    gross = gains if change > 0 else losses if change < 0 else None
    leaders, majority = [], None
    if gross:
        facing = {i: abs(v) for i, v in by_pool.items() if v * change > 0}
        peak = max(facing.values())
        majority = peak * 2 > gross
        for i, contribution in facing.items():
            if contribution == peak:
                first, last, _, _ = matched[i]
                leaders.append(dict(index=i, share_of_direction_pct=pct(peak, gross),
                                    without_pool=compare(earlier-first, latest-last),
                                    direction_persisted=(change-by_pool[i])*change > 0))
    detail = [dict(index=i, earlier_executions=first_n, latest_executions=last_n,
                   **compare(first, last)) for i, (first, last, first_n, last_n) in matched.items()]
    return dict(status="matched_protocol_sample", network=args.network, dex=venue,
                receipt=doc["result_id"], saved_at=doc["saved_at"], as_of=args.as_of,
                trending_duration=args.duration, page=args.page, minutes_per_window=args.minutes,
                source_window_end=None, page_pools=len(rows), matched_pools=len(matched),
                other_dex_indexes=other, excluded=excluded, total=compare(earlier, latest),
                attribution=effects, gross_gains_usd=str(gains), gross_losses_usd=str(losses),
                directional_gross_usd=str(gross) if gross else None, majority_single_pool=majority,
                largest_contributors=leaders, by_pool=detail)


if __name__ == "__main__":
    try:
        with localcontext() as context:
            context.prec = 100
            print(json.dumps(main(), allow_nan=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ArithmeticError, RecursionError) as error:
        reason = str(error) if type(error) is ValueError else "Missing or malformed evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

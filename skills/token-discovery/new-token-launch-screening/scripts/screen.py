"""Screen observed new pools using dated issuance and swap receipts."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
import re
import sys
import time

sys.path.extend(["/scripts", "/skill_io"])
from skill_inputs import data_directory, read_input
from board_request import DATASET as MEGAFILTER, SORTS, board_sort
from issuance import EVM, address, collect_origins, deployment_sql

BOARDS = "onchain:new_trending_pools:"
TRADES = "onchain:trades_liquidity_events:"
NATIVE = {
    "eth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    "base": "0x4200000000000000000000000000000000000006",
    "arbitrum": "0x82af49447d8a07e3bd95bd0d56f35241523fbab1",
    "bsc": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
    "solana": "So11111111111111111111111111111111111111112",
}


def stamp(value):
    if isinstance(value, (int, float)):
        return int(value)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("UTC offset required")
    return int(dt.timestamp())


def observed(doc):
    return stamp(doc.get("queried_at") or doc["saved_at"])


def range_bound(value):
    # Match the range connector's UTC convention without relaxing saved observation times.
    if not isinstance(value, str):
        return stamp(value)
    if value.isascii() and value.isdecimal():
        return int(value)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp())


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dollars(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) and n >= 0 else None


def relation(row, field):
    return ((row.get("relationships") or {}).get(field, {}).get("data") or {}).get("id")


def inventory(boards, hours, sort):
    pools, counts, pages = {}, Counter(), []
    filter_pages = [d for d in boards if d["dataset_id"] == MEGAFILTER]
    if filter_pages:
        if len(filter_pages) != len(boards):
            raise ValueError("Keep latest-pools and Megafilter samples separate")
        selectors = [{k: v for k, v in d["params"].items() if k not in ("networks", "page", "include")}
                     for d in filter_pages]
        if any(q != selectors[0] for q in selectors[1:]):
            raise ValueError("Megafilter pages must use the same selection criteria")
    for doc in boards:
        ds, params = doc["dataset_id"], doc["params"]
        rows = doc["result"]["pools"]
        page = dict(page=params.get("page", 1), receipt=doc["result_id"],
                    observed_at=utc(observed(doc)), rows=len(rows))
        if ds == MEGAFILTER:
            if params.get("pool_created_hour_max") != hours or params.get("sort") != board_sort(hours, sort):
                raise ValueError("Megafilter receipt differs from the requested pool age or sort")
            current = params.get("networks") or "global"
            page.update(dataset=ds, params=params)
        elif ds in {BOARDS+"new_pools", BOARDS+"new_pools_all"}:
            if sort and sort != "pool_created_at_desc":
                raise ValueError("A latest-pools receipt cannot establish the requested trending order")
            current = params["network"] if ds.endswith(":new_pools") else "global"
        else:
            raise ValueError("Expected a GeckoTerminal new-pools or age-filtered Megafilter page")
        page["scope"] = current
        pages.append(page)
        for row in rows:
            try:
                # Some network IDs include underscores. The pool address comes after the final one.
                net, suffix = row["resource_id"].rsplit("_", 1)
                pool = address(net, row["address"])
                if (address(net, suffix) != pool or (current != "global" and net not in current.split(","))
                        or relation(row, "network") not in (None, net)):
                    raise ValueError("Pool identity mismatch")
                sides = {}
                for side in ("base", "quote"):
                    rid = relation(row, side+"_token")
                    if not rid or not rid.startswith(net+"_"):
                        raise ValueError("Token identity mismatch")
                    token = address(net, rid[len(net)+1:])
                    if net in NATIVE and not re.fullmatch(
                            r"[1-9A-HJ-NP-Za-km-z]{32,44}" if net == "solana" else r"0x[0-9a-f]{40}", token):
                        raise ValueError("Invalid token address")
                    sides[side] = token
                opened = stamp(row["pool_created_at"])
                if sides["base"] == sides["quote"] or opened > observed(doc):
                    raise ValueError("Inconsistent pool")
            except (ValueError, TypeError, KeyError, AttributeError):
                counts["invalid_rows"] += 1
                continue
            key = net, pool
            if key in pools:
                counts["duplicate_pool_rows"] += 1
                if pools[key]["observed"] >= observed(doc):
                    continue
            pools[key] = dict(network=net, pool=pool, pair=row.get("name"), opened=opened,
                              reserve_usd=dollars(row.get("reserve_in_usd")), sides=sides,
                              observed=observed(doc), board_receipt=doc["result_id"])
    by_token = defaultdict(list)
    unsupported = Counter()
    for p in pools.values():
        n = p["network"]
        if n not in NATIVE:
            unsupported[n] += 1
            continue
        for side, token in p["sides"].items():
            if token in {NATIVE[n], "0x"+"0"*40, "0x"+"e"*40}:
                counts["native_sides"] += 1
                continue
            by_token[n, token].append((p, side))
    return by_token, dict(pages=pages, distinct_pools=len(pools), supported_tokens=len(by_token),
                          unsupported_pools=dict(unsupported), **counts)


def trade_pages(tapes):
    """Join explicitly linked range pages only for the same query and interval."""
    by_cursor = defaultdict(list)
    for d in tapes:
        q = d["params"]
        if q.get("cursor"):
            key = {k:v for k, v in q.items() if k != "cursor"}
            by_cursor[d["dataset_id"], json.dumps(key, sort_keys=True), q["cursor"]].append(d)
    for d in tapes:
        if d["params"].get("cursor"):
            continue
        pages = [d]
        seen = set()
        while True:
            cursor = next((c["next_cursor"] for c in pages[-1]["result"].get("context", [])
                           if c.get("next_cursor")), None)
            choices = by_cursor.get((d["dataset_id"], json.dumps(d["params"], sort_keys=True), cursor))
            if not choices or cursor in seen:
                break
            # An ambiguous continuation cannot establish a complete range.
            if any(page["result"] != choices[0]["result"] for page in choices[1:]):
                break
            nxt = max(choices, key=lambda page: (observed(page), page["result_id"]))
            pages.append(nxt)
            seen.add(cursor)
        yield pages


def window(pages, p, token, start, end):
    """Measure a half-open window only when the returned page covers its start and end."""
    doc = pages[0]
    q = doc["params"]
    if (q.get("network") != p["network"] or address(p["network"], q.get("pool_address")) != p["pool"]
            or q.get("cursor") or q.get("trade_volume_in_usd_greater_than", 0) != 0
            or q.get("include_anomalous")):
        return "different_trade_scope"
    if any(observed(page) < end for page in pages):
        return "receipt_before_window_end"
    is_range = doc["dataset_id"] == TRADES+"pool_trades_range"
    if is_range:
        try:
            lower, upper = range_bound(q["from"]), range_bound(q["to"])
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return "invalid_range_bounds"
        if not (lower <= start and upper >= end):
            return "range_does_not_cover_window"
    elif q.get("trading_period", "1d") != "1d" or start < observed(doc)-86400:
        return "outside_trade_lookback"
    rows = [r for page in pages for r in page["result"]["trades"]]
    times = [stamp(r["block_timestamp"]) for r in rows if r.get("block_timestamp")]
    if len(times) != len(rows):
        return "missing_trade_time"
    last = pages[-1]["result"]
    cursors = [c["next_cursor"] for c in last.get("context", []) if "next_cursor" in c]
    capped = bool(cursors[-1]) if cursors else len(last["trades"]) >= q.get("per_page", 100 if is_range else 300)
    if capped and (is_range or not times or min(times) >= start):
        return "truncated_trade_history"
    senders, events, amounts = set(), {}, []
    for row, when in zip(rows, times):
        if not start <= when < end:
            continue
        event = row.get("resource_id")
        if not event:
            return "missing_trade_identity"
        sent = address(p["network"], row.get("from_token_address"))
        received = address(p["network"], row.get("to_token_address"))
        if {sent, received} != set(p["sides"].values()):
            return "unresolved_swap_direction"
        sender = address(p["network"], row.get("tx_from_address")) if received == token else None
        if received == token and not sender:
            return "missing_buy_address"
        amount = dollars(row.get("volume_in_usd"))
        reading = (when, received, sender, amount)
        if event in events:
            if events[event] != reading:
                return "inconsistent_duplicate_trade"
            continue
        events[event] = reading
        if sender:
            senders.add(sender)
        amounts.append(amount)
    return events, dict(start=utc(start), end=utc(end), buyers=len(senders), trades=len(events),
                        volume_usd=sum(amounts) if None not in amounts else None, receipts=[d["result_id"] for d in pages])


def measure_window(tapes, pool, token, start):
    gaps, receipts = set(), set()
    first_events = reading = None
    conflict = False
    for pages in trade_pages(tapes):
        measured = window(pages, pool, token, start, start+300)
        if isinstance(measured, str):
            gaps.add(measured)
            continue
        events, observation = measured
        receipts.update(observation["receipts"])
        if first_events is None:
            first_events, reading = events, observation
        elif events != first_events:
            conflict = True
        elif observation["receipts"] < reading["receipts"]:
            reading = observation
    if conflict:
        return None, ["conflicting_trade_receipts"], sorted(receipts)
    return reading, sorted(gaps) or ["no_pool_trade_receipt"], []


def run(boards, evidence, hours=24, cutoff=None, plan=False, sort=None):
    items, coverage = inventory(boards, hours, sort)
    latest_board = max(observed(d) for d in boards)
    cutoff = latest_board if cutoff is None else stamp(cutoff)
    if not 0 < hours <= 24 or cutoff > int(time.time()):
        raise ValueError("Use a positive age limit of at most 24 hours and an observed cutoff")
    if cutoff < latest_board:
        raise ValueError("The scan cutoff precedes a board receipt")
    result = dict(cutoff=utc(cutoff), max_age_hours=hours, coverage=coverage, tokens=[])
    origins, confirmations = collect_origins(evidence)
    tapes = defaultdict(list)
    for d in evidence:
        if d.get("dataset_id") in {TRADES+"pool_trades", TRADES+"pool_trades_range"}:
            q = d["params"]
            tapes[q["network"], address(q["network"], q["pool_address"])].append(d)
    for (network, token), markets in sorted(items.items()):
        p, side = min(markets, key=lambda v: (v[0]["opened"], v[0]["pool"]))
        opened = p["opened"]
        age = cutoff-opened
        row = dict(network=network, token=token, pool=p["pool"], side=side, pair=p["pair"],
                   counter_token=p["sides"]["quote" if side == "base" else "base"],
                   sampled_pools=len(markets), opened_at=utc(opened), pool_age_seconds=age,
                   reserve_usd=p["reserve_usd"], reserve_observed_at=utc(p["observed"]),
                   board_receipt=p["board_receipt"])
        result["tokens"].append(row)
        proofs = origins.get((network, token), [])
        dates = {proof["time"] for proof in proofs}
        if len(dates) == 1:
            proof = proofs[0]
            row["issuance"] = dict(at=utc(proof["time"]), tx=proof["tx"], block=proof["block"], receipts=proof["receipts"])
        if age > hours*3600:
            row["status"] = "pool_outside_window"
        elif len(dates) > 1 or (dates and min(dates) > opened):
            row["status"] = "issuance_conflict"
        elif dates and cutoff-min(dates) > hours*3600:
            row["status"] = "old_token"
        elif age < 600:
            row.update(status="too_young", recheck_at=utc(opened+600) if hours*3600 >= 600 else None)
        else:
            row["age_band"] = next(label for limit, label in [(1800,"10–30m"), (3600,"30–60m"),
                                                              (21600,"1–6h"), (86401,"6–24h")] if age < limit)
            for key, start in [("opening", opened), ("recent", cutoff-300)]:
                row[key], gaps, conflict = measure_window(tapes[network, p["pool"]], p, token, start)
                if row[key] is None:
                    row[key+"_gaps"] = gaps
                    if conflict:
                        row[key+"_conflicting_receipts"] = conflict
            if not dates:
                row["status"] = "issuance_unverified"
            elif ((row["opening"] is not None and row["opening"]["buyers"] < 1)
                  or (row["recent"] is not None and row["recent"]["buyers"] < 2)):
                row["status"] = "below_buyer_threshold"
            elif row["opening"] is None or row["recent"] is None:
                row["status"] = "trade_coverage_gap"
            else:
                row["status"] = "qualified"
    coverage["statuses"] = dict(Counter(r["status"] for r in result["tokens"]))
    qualified = [r for r in result["tokens"] if r["status"] == "qualified"]
    for label in ("10–30m", "30–60m", "1–6h", "6–24h"):
        peers = sorted((r for r in qualified if r["age_band"] == label),
                       key=lambda r: (-r["recent"]["buyers"],
                                      -(r["recent"]["volume_usd"] if r["recent"]["volume_usd"] is not None else -1),
                                      r["network"], r["token"]))
        for rank, r in enumerate(peers, 1):
            r["peer_rank"] = rank
    if plan:
        result["bsc_mint_log_queries"] = confirmations
        needed = defaultdict(list)
        for row in result["tokens"]:
            if row["status"] == "issuance_unverified":
                needed[row["network"]].append(row["token"])
        result["deployment_queries"] = {n:deployment_sql(n, ts) for n, ts in needed.items() if n in EVM}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("primary")
    parser.add_argument("--board", action="append", default=[])
    parser.add_argument("--evidence", action="append", default=[])
    parser.add_argument("--hours", type=float, default=24, help="Maximum pool age in hours, including fractions")
    parser.add_argument("--sort", choices=SORTS, help="Explicit board sort override")
    parser.add_argument("--as-of", help="UTC cutoff to recheck previously observed pools")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()
    directory = data_directory(args.primary)
    boards = [read_input(args.primary), *(read_input(r, directory) for r in args.board)]
    evidence = [read_input(r, directory) for group in args.evidence for r in group.split(",")]
    print(json.dumps(run(boards, evidence, args.hours, args.as_of, args.plan, args.sort), allow_nan=False))

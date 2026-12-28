"""Match observed wallet trade and transfer events by EVM transaction hash."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import re

from skill_inputs import data_directory, read_input


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def instant(value, allow_date=False):
    if type(value) is int:
        return value
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if allow_date and t.utcoffset() is None:
        t = t.replace(tzinfo=timezone.utc)
    require(t.utcoffset() is not None, "Require an explicit UTC offset")
    return t.timestamp()


def address(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value), "Use a full EVM address")
    return value.lower()


def direction(row, owner):
    sender, recipient = row.get("from_address"), row.get("to_address")
    if not sender or not recipient:
        return "unverified_parties"
    sent, received = address(sender) == owner, address(recipient) == owner
    if sent and received:
        return "self"
    side = "in" if received else "out" if sent else None
    return side if side and side == row.get("direction") else "unverified_parties"


def observe(doc, args):
    dataset = doc["dataset_id"].removeprefix("data:")
    require(dataset in {"onchain:wallets:trades", "onchain:wallets:transfers"}, "Expected a wallet event page")
    kind = dataset.split(":")[-1]
    data, params = doc["result"], doc["params"]
    require(not any(obj.get(k) for obj in (doc, data) for k in ("error", "truncated", "partial")),
            "Incomplete saved document")
    require(params["network"] == args.network and address(params["address"]) == args.member,
            "Check network and wallet")
    require(instant(params["from"], True) == args.start and instant(params["to"], True) == args.end,
            "Requested and saved windows differ")
    retrieved = doc.get("saved_at") or doc.get("queried_at")
    require(args.end <= instant(retrieved), "Choose a closed interval")
    context = data.get("context") or []
    require(len(context) <= 1, "Ambiguous pagination state")
    cursor = context[0] if context else {}
    state = ("unknown" if "next_cursor" not in cursor else
             "terminal" if cursor["next_cursor"] is None else "more")
    records, hashes, counters = {}, set(), Counter()
    for event in data[kind]:
        when = event.get("block_timestamp")
        if when is None or not args.start <= instant(when) < args.end:
            counters["undated_or_outside_window"] += 1
            continue
        identity = event.get("resource_id")
        tx = event.get("tx_hash")
        if not identity or not isinstance(tx, str) or not re.fullmatch("0x[0-9a-fA-F]{64}", tx):
            counters["missing_event_or_tx_id"] += 1
            continue
        if identity in records:
            require(records[identity] == event, "Conflicting rows share a resource ID")
            counters["duplicates"] += 1
            continue
        records[identity] = event
        hashes.add(tx.lower())
        if kind == "trades":
            payer = event.get("tx_from_address")
            if not payer or address(payer) != args.member:
                counters["sender_unmatched_or_unknown"] += 1
            if event.get("is_anomalous") is True:
                counters["anomalous"] += 1
            side = event.get("kind")
            counters[side if side in ("buy", "sell") else "unknown_side"] += 1
        else:
            counters[direction(event, args.member)] += 1
    return kind, dict(result_id=doc.get("result_id"), retrieved_at=retrieved, cursor_state=state,
                      received=len(data[kind]), distinct_events=len(records),
                      distinct_transactions=len(hashes), hashes=sorted(hashes), counters=dict(counters))


def reconcile(args, documents):
    require(0 < args.start < args.end and args.end - args.start <= 30 * 86400,
            "Specify increasing Unix seconds over at most 30 days")
    args.member = address(args.member)
    pages = {}
    for doc in documents:
        kind, report = observe(doc, args)
        require(kind not in pages, "Use at most one page of each kind")
        pages[kind] = report
    match = None
    if len(pages) == 2:
        trades = set(pages["trades"]["hashes"])
        transfers = set(pages["transfers"]["hashes"])
        match = dict(shared=sorted(trades & transfers), only_on_trade_page=sorted(trades - transfers),
                     only_on_transfer_page=sorted(transfers - trades), union_count=len(trades | transfers))
    return dict(member=args.member, network=args.network, start_s=args.start, end_exclusive_s=args.end,
                scope="observed_pages_only", pages=pages, matched_hashes=match)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--add")
    parser.add_argument("--network", required=True)
    parser.add_argument("--member", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    args = parser.parse_args()
    try:
        docs = [read_input(args.receipt)]
        if args.add:
            docs.append(read_input(args.add, data_directory(args.receipt)))
        print(json.dumps(reconcile(args, docs), separators=(",", ":")))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))

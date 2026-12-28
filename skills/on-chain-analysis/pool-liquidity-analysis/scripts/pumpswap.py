"""Inspect finalized PumpSwap deposits and withdrawals for one pool and historical window."""
import argparse
from collections import defaultdict
from decimal import Decimal
import json
import struct

from skill_inputs import data_directory, read_input

PROGRAM = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
DATASET = "solana.get_transactions_for_address"
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
# PumpSwap's public Anchor IDL. The CPI event instruction starts with Anchor's emit_cpi tag.
ACTIONS = {bytes.fromhex("f223c68952e1f2b6"): "deposit", bytes.fromhex("b712469c946da122"): "withdraw"}
EMIT = bytes.fromhex("e445a52e51cb9a1d")
EVENTS = {bytes.fromhex("78f83d531f8e6b90"): "deposit", bytes.fromhex("1609851aa02c47c0"): "withdraw"}


def decode58(value):
    n = 0
    for ch in value:
        n = n * 58 + ALPHABET.index(ch)
    zeros = len(value) - len(value.lstrip("1"))
    return bytes(zeros) + n.to_bytes((n.bit_length()+7)//8, "big")


def request(pool, unit, start, end, cursor=None):
    if len(pool) > 44 or len(decode58(pool)) != 32 or unit not in ("slot", "time") or not 0 <= start <= end:
        raise ValueError("Supply a verified PumpSwap pool and an inclusive slot or Unix time range.")
    key = "slot" if unit == "slot" else "blockTime"
    config = dict(commitment="finalized", encoding="json", transactionDetails="full", sortOrder="asc",
                  limit=100, maxSupportedTransactionVersion=0, filters={key: {"gte": start, "lte": end}, "status": "succeeded"})
    if cursor is not None:
        config["paginationToken"] = cursor
    return dict(method="rest", dataset_id=DATASET, params={"address": pool, "config": config}, as_file=True)


def transaction_events(row, pool):
    tx, meta = row.get("transaction"), row.get("meta")
    if not isinstance(tx, dict) or not isinstance(meta, dict) or "err" not in meta:
        return [], False
    message = tx.get("message")
    if not isinstance(message, dict) or not isinstance(message.get("instructions"), list) or not isinstance(message.get("accountKeys"), list):
        return [], False
    if meta["err"] is not None or row["signature"] != tx["signatures"][0]:
        raise ValueError("Expected a successful matching Solana transaction.")
    loaded = meta.get("loadedAddresses") or {}
    keys = message["accountKeys"] + loaded.get("writable", []) + loaded.get("readonly", [])
    lookup_complete = not message.get("addressTableLookups") or "loadedAddresses" in meta and meta["loadedAddresses"] is not None
    if not lookup_complete:
        return [], False
    groups = {entry["index"]: entry["instructions"] for entry in meta.get("innerInstructions") or []}
    decimals = defaultdict(set)
    for table in ("preTokenBalances", "postTokenBalances"):
        for balance in meta.get(table) or []:
            scale = (balance.get("uiTokenAmount") or {}).get("decimals")
            if type(scale) is int and 0 <= scale <= 255:
                decimals[balance["mint"]].add(scale)
    actions = []
    for index, outer in enumerate(message["instructions"]):
        group_actions = defaultdict(list)
        settlements = defaultdict(list)
        for offset, ix in enumerate([outer, *groups.get(index, [])]):
            if keys[ix["programIdIndex"]] != PROGRAM:
                continue
            data = decode58(ix["data"])
            kind = ACTIONS.get(data[:8])
            if kind and keys[ix["accounts"][0]] == pool:
                if len(data) < 32:
                    raise ValueError("Incomplete PumpSwap action.")
                accounts = [keys[i] for i in ix["accounts"]]
                units = struct.unpack_from("<Q", data, 8)[0]
                if not units:
                    continue
                action = dict(kind=kind, slot=row["slot"], block_time=row.get("block_time"), signature=row["signature"],
                              instruction=index, inner_ordinal=offset or None, user=accounts[2],
                              base_mint=accounts[3], quote_mint=accounts[4], lp_amount_raw=str(units),
                              base_amount_raw=None, quote_amount_raw=None)
                actions.append(action)
                group_actions[kind, units, decode58(accounts[2])].append(action)
            elif data[:8] == EMIT and data[8:16] in EVENTS and len(data) >= 168:
                # The event contains actual amounts after the four reserve fields. Instruction arguments are limits.
                lp, = struct.unpack_from("<Q", data, 24)
                base, quote = struct.unpack_from("<QQ", data, 80)
                if data[104:136] == decode58(pool):
                    settlements[EVENTS[data[8:16]], lp, data[136:168]].append((base, quote))
        for key, entries in group_actions.items():
            paid = settlements[key]
            if len(entries) == len(paid) == 1:
                entries[0]["base_amount_raw"], entries[0]["quote_amount_raw"] = map(str, paid[0])
    for action in actions:
        for side in ("base", "quote"):
            scales = decimals[action[side + "_mint"]]
            scale = next(iter(scales)) if len(scales) == 1 else None
            raw = action[side + "_amount_raw"]
            action[side + "_decimals"] = scale
            action[side + "_amount"] = format(Decimal(raw).scaleb(-scale), "f") if raw is not None and scale is not None else None
    return actions, meta.get("innerInstructions") is not None


def analyze(pool, unit, start, end, docs):
    cursor = None
    seen_cursors, signatures = set(), set()
    events, receipts, incomplete = [], [], []
    for doc in docs:
        q = request(pool, unit, start, end, cursor)
        if cursor in seen_cursors or doc["dataset_id"] != DATASET or doc["params"] != q["params"]:
            raise ValueError("Unexpected or duplicate PumpSwap history page.")
        seen_cursors.add(cursor)
        receipts.append(doc.get("result_id"))
        result = doc["result"]
        for row in result["transactions"]:
            point = row["slot"] if unit == "slot" else row["block_time"]
            signature = row["signature"]
            if point is None or not start <= point <= end or signature in signatures:
                raise ValueError("Duplicate transaction or transaction outside the requested window.")
            signatures.add(signature)
            found, decoded = transaction_events(row, pool)
            events.extend(found)
            if not decoded:
                incomplete.append(signature)
        page, = result["page"]
        cursor = page["next_cursor"]
        if cursor is not None and (not isinstance(cursor, str) or not cursor or cursor in seen_cursors):
            raise ValueError("Invalid or repeated PumpSwap continuation.")
    if not receipts:
        raise ValueError("Supply the first history page.")
    return dict(pool=pool, unit=unit, start=start, end=end, complete=cursor is None and not incomplete,
                next_cursor=cursor, transactions_with_incomplete_instructions=incomplete,
                observed_counts={kind: sum(e["kind"] == kind for e in events) for kind in ("deposit", "withdraw")},
                events=events, evidence=receipts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", nargs="?")
    parser.add_argument("--pool", required=True)
    parser.add_argument("--unit", choices=["slot", "time"], required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--cursor")
    parser.add_argument("--receipt-ids", type=json.loads, default=[])
    args = parser.parse_args()
    window = (args.pool, args.unit, args.start, args.end)
    if args.prepare and not args.primary:
        out = request(*window, args.cursor)
    elif args.primary and not args.prepare and args.cursor is None:
        directory = data_directory(args.primary)
        out = analyze(*window, [read_input(args.primary), *(read_input(i, directory) for i in args.receipt_ids)])
    else:
        parser.error("Prepare one page or provide saved receipts in pagination order.")
    print(json.dumps(out))

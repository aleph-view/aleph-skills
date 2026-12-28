"""Read a finalized direct PumpSwap execution, its settlement and its transaction fee."""
import argparse
from decimal import Decimal as D, getcontext
import json
import struct

from pumpswap import PROGRAM, EMIT, decode58
from settlement import comparison
from skill_inputs import read_input

getcontext().prec = 100
TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
BUDGET = "ComputeBudget111111111111111111111111111111"
ACTIONS = {"66063d1201daebea": "buy", "c62e1552b4d9e870": "buy", "33e685a4017f83ad": "sell"}
EVENT = {"buy": bytes.fromhex("67f4521f2cf57777"), "sell": bytes.fromhex("3e2f370aa503dc2a")}


def request(s):
    if s["network"] != "solana" or len(decode58(s["tx"])) != 64:
        raise ValueError("Expected a Solana transaction signature.")
    for k in ("pool", "wallet", "token_in", "token_out"):
        if len(decode58(s[k])) != 32:
            raise ValueError("Invalid Solana public key.")
    if s["token_in"] == s["token_out"]:
        raise ValueError("Supply distinct input and output mints.")
    return dict(method="rest", dataset_id="solana.get_transaction", as_file=True, params=dict(signature=s["tx"],
                config=dict(commitment="finalized", encoding="json", maxSupportedTransactionVersion=0)))


def reconcile(s, doc):
    q = request(s)
    if doc.get("dataset_id") != q["dataset_id"] or doc["params"] != q["params"]:
        raise ValueError("Unexpected Solana transaction receipt.")
    base = dict(network="solana", tx=s["tx"], pool=s["pool"], wallet=s["wallet"], token_in=s["token_in"],
                token_out=s["token_out"], evidence=doc.get("result_id"), actual_slippage_bps=None)
    rows = doc["result"]["transactions"]
    if not rows:
        return dict(base, status="receipt_unavailable")
    row, = rows
    tx, meta = row["transaction"], row["meta"]
    if tx["signatures"][0] != s["tx"]:
        raise ValueError("Transaction signature mismatch.")
    msg = tx["message"]
    if not meta or "err" not in meta or meta.get("fee") is None:
        return dict(base, status="metadata_unavailable")
    base.update(slot=row["slot"], block_time=row.get("block_time"), fee_lamports=str(meta["fee"]),
                fee_payer=msg["accountKeys"][0], actual_in_raw=None, actual_out_raw=None)
    # Explicit compute limit and price determine the included priority fee, rounded up to lamports.
    limit, price = [], []
    for ix in msg["instructions"]:
        idx = ix["programIdIndex"]
        if idx < len(msg["accountKeys"]) and msg["accountKeys"][idx] == BUDGET:
            data = decode58(ix["data"])
            if len(data) == 5 and data[0] == 2:
                limit.append(int.from_bytes(data[1:], "little"))
            if len(data) == 9 and data[0] == 3:
                price.append(int.from_bytes(data[1:], "little"))
    if len(limit) == len(price) == 1:
        priority = (min(limit[0], 1400000)*price[0]+999999)//1000000
        if priority <= meta["fee"]:
            base["priority_included_lamports"] = str(priority)
    if meta["err"] is not None:
        return dict(base, status="failed", transaction_error=meta["err"])
    if msg.get("addressTableLookups") and not isinstance(meta.get("loadedAddresses"), dict):
        return dict(base, status="address_lookup_unavailable")
    loaded = meta.get("loadedAddresses") or {}
    keys = msg["accountKeys"] + loaded.get("writable", []) + loaded.get("readonly", [])
    outer = msg["instructions"]
    actions = [(i, ix, ACTIONS.get(decode58(ix["data"])[:8].hex())) for i, ix in enumerate(outer) if keys[ix["programIdIndex"]] == PROGRAM]
    if len(actions) != 1 or not actions[0][2]:
        return dict(base, status="direct_swap_unresolved")
    index, ix, kind = actions[0]
    ac = [keys[n] for n in ix["accounts"]]
    base_mint, quote_mint = ac[3:5]
    pair = [quote_mint, base_mint] if kind == "buy" else [base_mint, quote_mint]
    if (ac[:2] != [s["pool"],s["wallet"]] or pair != [s["token_in"],s["token_out"]] or
            any(pid not in (TOKEN, TOKEN_2022) for pid in ac[11:13])):
        return dict(base, status="pool_wallet_pair_or_token_program_unmatched")
    inner = next((g["instructions"] for g in meta.get("innerInstructions") or [] if g["index"] == index), [])
    events, net = [], [0, 0]
    for sub in inner:
        pid = keys[sub["programIdIndex"]]
        data = decode58(sub["data"])
        if pid == PROGRAM and data.startswith(EMIT+EVENT[kind]) and len(data) >= 256:
            if data[128:256] == b"".join(decode58(k) for k in [s["pool"],s["wallet"],*ac[5:7]]):
                events.append(data)
        if pid in (TOKEN, TOKEN_2022) and data[:1] in (b"\x03", b"\x0c"):
            checked = data[0] == 12
            if len(data) != (10 if checked else 9):
                raise ValueError("Malformed token transfer.")
            src = keys[sub["accounts"][0]]
            dst = keys[sub["accounts"][2 if checked else 1]]
            n = int.from_bytes(data[1:9], "little")
            for j, user_account in enumerate(ac[5:7]):
                net[j] += n*((dst == user_account) - (src == user_account))
    # Token-2022 transfer amounts can be gross of a withheld fee. Require a matching wallet balance change.
    for j, pid in enumerate(ac[11:13]):
        if pid != TOKEN_2022:
            continue
        amounts = []
        for table in ("preTokenBalances", "postTokenBalances"):
            rows = [b for b in meta.get(table) or [] if b["accountIndex"] == ix["accounts"][5+j]
                    and b.get("owner") == s["wallet"] and b["mint"] == ac[3+j] and b.get("programId") == pid]
            if len(rows) == 1:
                amounts.append(int(rows[0]["uiTokenAmount"]["amount"]))
        if len(amounts) != 2 or amounts[1] - amounts[0] != net[j]:
            return dict(base, status="token_2022_wallet_delta_unverified")
    if len(events) != 1:
        return dict(base, status="settlement_event_unavailable")
    data, = events
    fields = struct.unpack_from("<14Q", data, 16)
    actual = (fields[13], fields[1]) if kind == "buy" else (fields[1], fields[13])
    debit_credit = (-net[1], net[0]) if kind == "buy" else (-net[0], net[1])
    if actual != debit_credit or min(actual) <= 0:
        return dict(base, status="event_transfer_mismatch")
    base.update(status="settled_pool_leg", side=kind, actual_in_raw=str(actual[0]), actual_out_raw=str(actual[1]),
                fee_mint=quote_mint, lp_fee_raw=str(fields[9]), protocol_fee_raw=str(fields[11]))
    if kind == "sell":
        base["min_quote_amount_out_raw"] = str(fields[2])  # Signed sell floor echoed by SellEvent.
    if len(data) >= 368:
        base["creator_fee_raw"] = str(struct.unpack_from("<Q", data, 360)[0])
    scales = {}
    for bal in (meta.get("preTokenBalances") or []) + (meta.get("postTokenBalances") or []):
        scales.setdefault(bal["mint"], set()).add(bal["uiTokenAmount"]["decimals"])
    if all(len(scales.get(k, [])) == 1 for k in pair):
        amounts = [D(n).scaleb(-next(iter(scales[k]))) for k,n in zip(pair,actual)]
        base.update(actual_in=amounts[0], actual_out=amounts[1], effective_out_per_in=amounts[1]/amounts[0])
    # A wrapped SOL account can be funded, synchronized and closed around the swap.
    # Other top-level transfers may add order costs beyond this verified pool leg.
    def housekeeping(ix):
        pid = keys[ix["programIdIndex"]]
        data = decode58(ix["data"])
        accounts = [keys[i] for i in ix["accounts"]]
        wrapped = "So11111111111111111111111111111111111111112"
        wsol = next((ac[5+j] for j in (0,1) if ac[3+j] == wrapped), None)
        if pid == BUDGET:
            return True
        if pid == "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL":
            return len(accounts) >= 4 and accounts[1] in ac[5:7] and accounts[2] == s["wallet"] and accounts[3] in ac[3:5]
        if pid == "11111111111111111111111111111111":
            return (len(data) == 12 and int.from_bytes(data[:4], "little") == 2 and accounts == [s["wallet"], wsol]
                    and s["token_in"] == wrapped and int.from_bytes(data[4:], "little") == actual[0])
        if pid == TOKEN and wsol is not None:
            return ((data == bytes([17]) and accounts == [wsol]) or
                    (data == bytes([9]) and accounts == [wsol, s["wallet"], s["wallet"]]))
        return False
    if all(i == index or housekeeping(ix) for i, ix in enumerate(outer)):
        base.update(comparison(s, actual, s["pool"], row.get("block_time")))
    else:
        base["quote_gap"] = "Additional transaction instructions require whole-order attribution."
    return base


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", nargs="?")
    parser.add_argument("--scope", type=json.loads, required=True)
    parser.add_argument("--prepare", action="store_true")
    args = parser.parse_args()
    out = request(args.scope) if args.prepare else reconcile(args.scope, read_input(args.primary))
    print(json.dumps(out, default=lambda n: format(n, "f")))

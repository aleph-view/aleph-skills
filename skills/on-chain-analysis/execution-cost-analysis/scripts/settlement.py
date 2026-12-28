"""Reconcile one mined swap against its receipt and any contemporaneous order record."""
from decimal import Decimal as D

from pool_abi import EVENTS, TRANSFER
from pool_events import decode, evm_address, topic_value, words
from pool_requests import address


def comparison(s, actual, pool, stamp):
    result = dict(actual_slippage_bps=None, fill_vs_requested=None)
    ticket = s.get("submitted_quote")
    requested = int(s["amount_raw"]) if "amount_raw" in s else None
    if requested is not None:
        result["fill_vs_requested"] = ("full" if actual[0] == requested else
                                       "partial" if actual[0] < requested else "over_requested")
    if not ticket:
        return result
    # A caller transcribes an original wallet/router record. Block-time replays have no submission record.
    if s["network"] != "solana":
        try:
            ticket = dict(ticket)
            for name in ("wallet", "token_in", "token_out", "pool", "tx"):
                ticket[name] = address(ticket.get(name), 32 if name == "tx" else 20)
        except ValueError:
            return dict(result, quote_gap="Submission record contains an invalid EVM identifier.")
    expected = ticket.get("amount_out_raw")
    if (ticket.get("type") != "submission_record" or not ticket.get("source_ref")
            or any(ticket.get(k) != s[k] for k in ("network", "tx", "token_in", "token_out"))
            or ticket.get("wallet") != s.get("wallet") or not s.get("wallet")
            or not isinstance(ticket.get("pool"), str) or not ticket["pool"]
            or type(ticket.get("quoted_at")) is not int or type(ticket.get("submitted_at")) is not int
            or stamp is None or not 0 < ticket["quoted_at"] <= ticket["submitted_at"] <= stamp
            or str(ticket.get("amount_in_raw")) != str(actual[0])
            or requested not in (None, actual[0]) or not str(expected).isascii() or not str(expected).isdecimal() or int(expected) <= 0):
        result["quote_gap"] = "Submission reference, timestamp, wallet, pair or exact filled size does not match."
        return result
    result.update(actual_slippage_bps=(1-D(actual[1])/int(expected))*10000,
                  route_changed=ticket["pool"] != pool, quoted_amount_out_raw=str(expected),
                  quote_source=ticket["source_ref"], quoted_at=ticket["quoted_at"], submitted_at=ticket["submitted_at"])
    return result


def gas_cost(network, receipt, header):
    gas = int(receipt["gasUsed"], 16)
    price = int(receipt["effectiveGasPrice"], 16)
    execution = gas * price
    priority = None
    if network == "ethereum" and header.get("baseFeePerGas") is not None:
        priority = gas * (price - int(header["baseFeePerGas"], 16))
        if priority < 0:
            raise ValueError("Gas price below the included block base fee.")
    total = execution
    if network == "base":
        total = execution + int(receipt["l1Fee"], 16) if receipt.get("l1Fee") is not None else None
        if receipt.get("operatorFeeScalar") or receipt.get("operatorFeeConstant"):
            # Handling a nonzero operator schedule requires that fork's fee formula.
            if any(int(receipt.get(k) or "0x0", 16) for k in ("operatorFeeScalar", "operatorFeeConstant")):
                total = None
    if int(receipt.get("type", "0x0"), 16) == 3 and total is not None:
        total = (total + int(receipt["blobGasUsed"],16)*int(receipt["blobGasPrice"],16)
                 if receipt.get("blobGasUsed") and receipt.get("blobGasPrice") else None)
    return dict(payer=address(receipt["from"]), execution_wei=str(execution),
                priority_included_wei=str(priority) if priority is not None else None,
                total_wei=str(total) if total is not None else None)


def review(s, docs, header, decimals, prices):
    from execution import verified
    rows = docs["receipt"]["result"]["receipts"] if "receipt" in docs else []
    if not rows:
        return dict(mode="receipt", status="receipt_unavailable")
    row, = rows
    r = row["receipt"]
    if (address(r["transactionHash"], 32) != s["tx"] or int(r["blockNumber"],16) != s["block"]
            or address(r["blockHash"], 32) != header["hash"].lower()):
        raise ValueError("Receipt does not match the transaction and pinned block.")
    gas = gas_cost(s["network"], r, header)
    if gas["total_wei"] is not None and "native" in prices:
        gas["usd"] = D(gas["total_wei"]).scaleb(-18)*prices["native"]["usd"]
    status = int(r["status"],16)
    if status not in (0,1):
        raise ValueError("Unknown receipt status.")
    result = dict(mode="receipt", tx=s["tx"], status="mined" if status else "reverted",
                  network_fee=gas, actual_in_raw=None, actual_out_raw=None)
    if not status:
        return result
    by_pool = {p["address"]: p for p in s["pools"] if verified(s, docs, p)}
    wallet = s.get("wallet", gas["payer"])
    tokens = [s["token_in"], s["token_out"]]
    movements = [[], []]
    swaps = []
    all_swaps = 0
    for log in r["logs"]:
        if (log.get("removed") or address(log["transactionHash"],32) != s["tx"] or
                address(log["blockHash"],32) != header["hash"].lower()):
            raise ValueError("Unexpected receipt log.")
        topics = log["topics"]
        if not topics:
            continue
        emitter = address(log["address"])
        signature = topics[0].lower()
        if any(events.get(signature) == "Swap" for events in EVENTS.values()):
            all_swaps += 1
        if emitter in by_pool and EVENTS[by_pool[emitter]["version"]].get(signature) == "Swap":
            block = hex(s["block"])
            filt = dict(address=emitter, fromBlock=block, toBlock=block, topics=[signature])
            event = decode(by_pool[emitter]["version"], log, {"params":{"filter":filt}})
            delta = list(map(int, event["amounts_raw"]))
            if tokens[0] > tokens[1]:
                delta.reverse()
            swaps.append(dict(pool=emitter, delta_in=delta[0], delta_out=delta[1]))
        if emitter in tokens and signature == TRANSFER and len(topics) == 3:
            src, dst = (evm_address(topic_value(t)) for t in topics[1:])
            n, = words(log["data"], 1)
            if src == wallet or dst == wallet:
                movements[tokens.index(emitter)].append((src, dst, n))
    result.update(wallet=wallet, observed_pool_swaps=swaps)
    if len(swaps) != 1 or all_swaps != 1:
        return dict(result, gap="A single verified pool execution could not be isolated.")
    swap, = swaps
    paid, received = swap["delta_in"], -swap["delta_out"]
    # Require one debit and one credit matching the pool amounts. Both transfers must connect the wallet and pool directly.
    if (paid <= 0 or received <= 0 or [len(m) for m in movements] != [1, 1]
            or movements[0][0][0] != wallet or movements[0][0][2] != paid
            or movements[1][0][1] != wallet or movements[1][0][2] != received
            or movements[0][0][1] != swap["pool"] or movements[1][0][0] != swap["pool"]):
        return dict(result, gap="Pool leg found. Wallet settlement could not be reconciled to this single swap.")
    result.update(actual_in_raw=str(paid), actual_out_raw=str(received), pool=swap["pool"])
    if None not in decimals:
        amount_in, amount_out = [D(n).scaleb(-d) for n,d in zip((paid,received), decimals)]
        result.update(actual_in=amount_in, actual_out=amount_out, effective_out_per_in=amount_out/amount_in)
        if {"input","output"} <= prices.keys():
            shortfall = amount_in*prices["input"]["usd"] - amount_out*prices["output"]["usd"]
            result["oracle_value_shortfall_usd"] = shortfall
            if "usd" in gas and gas["payer"] == wallet:
                result["oracle_shortfall_plus_network_fee_usd"] = shortfall + gas["usd"]
    result.update(comparison(dict(s, wallet=wallet), (paid, received), swap["pool"], int(header["timestamp"],16)))
    return result

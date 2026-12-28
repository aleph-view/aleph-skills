"""Check directly linked liquidity movements between two independently measured pools."""
import argparse
import json

from pool_abi import TRANSFER
from pool_events import evm_address, topic_value, words
from pool_requests import address, request
from skill_inputs import data_directory, read_input


def report(doc):
    if doc.get("source") != "run_python" or doc["result"].get("exit_code") != 0:
        raise ValueError("Supply a successful saved pool analysis.")
    return json.loads(doc["result"]["stdout"])


def compare(source, destination, receipts, prepare=False):
    a, b = source["scope"], destination["scope"]
    if (a["pool"] == b["pool"] or any(a[k] != b[k] for k in ("network","reference_block","target_block"))
            or not all(r["identity_verified"] and r["flows"] is not None for r in (source,destination))):
        raise ValueError("Supply complete event coverage for two distinct verified pools on the same chain and blocks.")
    if any("position_events" not in r["flows"] for r in (source, destination)):
        raise ValueError("Supply full pool analyses with individual LP events for both pools.")
    if not {a["token0"],a["token1"]} & {b["token0"],b["token1"]}:
        raise ValueError("A direct movement requires a shared asset.")
    def indexed(r, adding):
        result = {}
        for event in r["flows"]["position_events"]:
            is_match = event["kind"] == ("Mint" if adding else "Burn")
            if event["kind"] == "ModifyLiquidity":
                delta = int(event["liquidity_delta"])
                is_match = delta > 0 if adding else delta < 0
            if is_match:
                result.setdefault(event["tx"],[]).append(event)
        return result
    burns, mints = indexed(source,False), indexed(destination,True)
    pairs = {tx:(burns[tx],mints[tx]) for tx in sorted(burns.keys() & mints.keys())}
    plan = {tx:request(a,"eth_get_transaction_receipt",{"transaction_hash":tx}) for tx in pairs}
    if prepare:
        return plan
    result = {tx:dict(status="same_transaction_candidate", transfers=[], receipt_id=None) for tx in pairs}
    checked = set()
    for doc in receipts:
        tx = doc["params"].get("transaction_hash")
        if tx not in plan or tx in checked or doc.get("dataset_id") != plan[tx]["dataset_id"] or doc["params"] != plan[tx]["params"]:
            raise ValueError("Unexpected or duplicate migration transaction receipt.")
        checked.add(tx)
        rows = doc["result"]["receipts"]
        if not rows:
            continue
        row, = rows
        receipt = row["receipt"]
        exits, additions = pairs[tx]
        block_hashes = {e["block_hash"] for e in exits+additions}
        if (address(receipt["transactionHash"],32) != tx or int(receipt["status"],16) != 1
                or block_hashes != {address(receipt["blockHash"],32)}):
            raise ValueError("Transaction failed or does not match the LP event block.")
        entry = result[tx]
        entry["receipt_id"] = doc.get("result_id")
        if len(exits) != 1 or len(additions) != 1 or "v4" in (a["version"],b["version"]):
            continue
        burn, mint = exits[0], additions[0]
        cash = burn
        if a["version"] == "v3":
            collects = [e for e in source["flows"]["position_events"] if e["kind"] == "Collect"
                        and e["tx"] == tx and e["index"] > burn["index"]
                        and all(e[k] == burn[k] for k in ("owner","lower","upper"))]
            if len(collects) != 1:
                continue
            cash = collects[0]
        if cash["recipient"] != b["pool"] or cash["index"] >= mint["index"]:
            continue
        for i, token in enumerate((a["token0"],a["token1"])):
            if token not in (b["token0"],b["token1"]):
                continue
            j = int(token == b["token1"])
            n = int(cash["amounts_raw"][i])
            if n <= 0 or n != int(burn["amounts_raw"][i]) or n != int(mint["amounts_raw"][j]):
                continue
            direct = []
            for log in receipt["logs"]:
                topics = log["topics"]
                if (address(log["address"]) == token and len(topics) == 3 and topics[0].lower() == TRANSFER
                        and [evm_address(topic_value(t)) for t in topics[1:]] == [a["pool"], b["pool"]]
                        and int(log["logIndex"],16) < cash["index"] and words(log["data"],1)[0] == n):
                    direct.append(int(log["logIndex"],16))
            if len(direct) == 1:
                entry["transfers"].append(dict(token=token, amount_raw=str(n), log_index=direct[0]))
        if entry["transfers"]:
            entry["status"] = "direct_asset_flow_verified"
    return dict(source_pool=a["pool"], destination_pool=b["pool"], transactions=result,
                coverage="Same-transaction LP changes and direct token transfers. Routed and cross-transaction migrations remain open.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--destination",required=True)
    parser.add_argument("--prepare",action="store_true")
    parser.add_argument("--receipt-ids",type=json.loads,default=[])
    args = parser.parse_args()
    directory = data_directory(args.primary)
    first, second = read_input(args.primary), read_input(args.destination,directory)
    out = compare(report(first),report(second),[read_input(v,directory) for v in args.receipt_ids],args.prepare)
    if not args.prepare:
        out["analysis_receipts"] = [first["result_id"],second["result_id"]]
    print(json.dumps(out))

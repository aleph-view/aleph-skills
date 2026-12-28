"""Targeted archival reads for opening positions missing from a later list."""
import json
import re

EVM_CALL = {1: "ethereum.eth_call", 8453: "base.eth_call", 56: "bsc.eth_call"}


def followup(holder_params, snapshot, address):
    if "mint" in holder_params:
        dataset = "solana.get_account_info"
        params = dict(address=address, config=dict(slot=snapshot["slot"], encoding="jsonParsed"))
    else:
        dataset = EVM_CALL.get(holder_params["chain_id"])
        if dataset is None or snapshot["block_height"] is None:
            return None
        call = dict(to=holder_params["token_address"], input="0x70a08231" + address[2:].zfill(64))
        params = dict(transaction=call, block=hex(snapshot["block_height"]))
    return dict(dataset_id=dataset, params=params, method="rest", as_file=True)


def key(doc):
    return doc["dataset_id"], json.dumps(doc["params"], sort_keys=True)


def amount(doc, mint, token_programs):
    if doc.get("method", "rest") != "rest":
        raise ValueError("A targeted historical balance requires a REST receipt.")
    if doc["dataset_id"] in EVM_CALL.values():
        row, = doc["result"]["calls"]
        value = row["return_data"]
        if not isinstance(value, str) or not re.fullmatch(r"0x[0-9a-fA-F]{64}", value):
            raise ValueError("Expected one ABI-encoded ERC-20 balance.")
        return int(value, 16)
    account, = doc["result"]["accounts"]
    context, = doc["result"]["context"]
    if account["address"] != doc["params"]["address"] or context["slot"] != doc["params"]["config"]["slot"]:
        raise ValueError("The tracked token account or archived slot differs from the request.")
    if account["exists"] is False:
        return 0
    data = account.get("data")
    parsed = data.get("parsed", {}) if isinstance(data, dict) else {}
    info = parsed.get("info", {})
    if account["owner_program"] not in token_programs or parsed.get("type") != "account" or info.get("mint") != mint:
        return None
    raw = info["tokenAmount"]["amount"]
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]+", raw):
        raise ValueError("Expected an exact archived token-account balance.")
    return int(raw)

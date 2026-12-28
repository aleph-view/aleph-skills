"""Verify token creation against chain-specific source receipts."""
import re
from collections import defaultdict
from datetime import datetime, timezone

# GeckoTerminal network ID -> Dune schema, Aleph RPC namespace.
EVM = {"base": ("base", "base"), "eth": ("ethereum", "ethereum"),
       "bsc": ("bnb", "bsc"), "arbitrum": ("arbitrum", "arbitrum")}
PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
            "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def address(network, value):
    return value.lower() if value and network in EVM else value


def deployment_sql(network, tokens):
    if not tokens or not all(re.fullmatch(r"0x[0-9a-f]{40}", t) for t in tokens):
        raise ValueError("Expected EVM token contract addresses")
    return ("SELECT concat('0x', lower(to_hex(address))) AS token, to_unixtime(block_time) AS issued_at, "
            "block_number, concat('0x', lower(to_hex(tx_hash))) AS tx_hash "
            f"FROM {EVM[network][0]}.creation_traces WHERE address IN ({', '.join(sorted(set(tokens)))})")


def bsc_mints_sql(rows):
    """Restrict canonical mint logs to the deployment transactions and their UTC partitions."""
    if not rows:
        return None
    hashes = sorted({r["tx_hash"] for r in rows})
    if not all(re.fullmatch(r"0x[0-9a-f]{64}", tx) for tx in hashes):
        raise ValueError("Invalid deployment transaction hash")
    days = sorted({datetime.fromtimestamp(r["issued_at"], timezone.utc).date().isoformat() for r in rows})
    partitions = ", ".join(f"DATE '{day}'" for day in days)
    zero = "0x" + "0"*64
    return ("SELECT DISTINCT concat('0x', lower(to_hex(contract_address))) AS token, block_number, "
            "concat('0x', lower(to_hex(tx_hash))) AS tx_hash FROM bnb.logs "
            f"WHERE block_date IN ({partitions}) AND tx_hash IN ({', '.join(hashes)}) "
            f"AND topic0 = {TRANSFER} AND topic1 = {zero} AND topic2 IS NOT NULL "
            f"AND topic3 IS NULL AND length(data) = 32 AND data <> {zero}")


def solana_proofs(doc):
    params = doc["params"]
    if params.get("config", {}).get("commitment") != "finalized":
        return
    mint = params["address"]
    for row in doc["result"]["transactions"]:
        meta = row.get("meta") or {}
        tx = row.get("transaction") or {}
        if meta.get("err", "unknown") is not None or not tx.get("signatures") or not row.get("block_time"):
            continue
        instructions = list(tx.get("message", {}).get("instructions", []))
        for group in meta.get("innerInstructions") or []:
            instructions.extend(group["instructions"])
        for ix in instructions:
            parsed = ix.get("parsed") or {}
            if (ix.get("programId") in PROGRAMS and isinstance(parsed, dict)
                    and parsed.get("type") in {"initializeMint", "initializeMint2"}
                    and parsed.get("info", {}).get("mint") == mint):
                yield ("solana", mint), dict(time=row["block_time"], tx=tx["signatures"][0],
                                             block=row["slot"], receipts=[doc["result_id"]])
                break


def confirms_contract(receipt, token):
    if (receipt.get("contractAddress") or "").lower() == token:
        return True
    for log in receipt.get("logs") or []:
        topics = log.get("topics") or []
        if (not log.get("removed") and (log.get("address") or "").lower() == token and len(topics) == 3
                and topics[:2] == [TRANSFER, "0x" + "0" * 64] and int(log.get("data") or "0", 16) > 0):
            return True
    return False


def collect_origins(documents):
    origins = defaultdict(list)
    transactions = {}
    code_at_block = {}
    confirmations = {}
    sql_docs = {d["query"]:d for d in documents if d.get("method") == "sql"}
    for doc in documents:
        dataset = doc.get("dataset_id", "")
        if dataset == "solana.get_transactions_for_address":
            for key, proof in solana_proofs(doc):
                origins[key].append(proof)
        for network, (_, rpc) in EVM.items():
            if dataset == rpc + ".eth_get_code":
                q, rows = doc["params"], doc["result"]["contracts"]
                if len(rows) == 1 and re.fullmatch(r"0x[0-9a-f]+", q["block"]):
                    code_at_block[network, q["address"].lower(), int(q["block"], 16)] = (
                        rows[0]["bytecode"], doc["result_id"])
            if dataset == rpc + ".eth_get_transaction_receipt":
                for row in doc["result"]["receipts"]:
                    rc = row["receipt"]
                    if rc and rc.get("transactionHash") == doc["params"]["transaction_hash"] and rc.get("status") == "0x1":
                        transactions[(network, rc["transactionHash"])] = (rc, doc["result_id"])

    for doc in documents:
        if doc.get("method") != "sql":
            continue
        query = doc["query"]
        if " FROM bnb.logs " in query:
            continue
        tokens = re.findall(r"0x[0-9a-f]{40}\b", query)
        if not tokens:
            raise ValueError("Use the deployment query returned by --plan")
        network = next((n for n in EVM if query == deployment_sql(n, tokens)), None)
        if network is None:
            raise ValueError("Unrecognized deployment query")
        rows = doc["result"]["rows"]
        logged = {}
        if network == "bsc" and rows:
            confirmation = bsc_mints_sql(rows)
            confirmations[doc["result_id"]] = confirmation
            if confirmation in sql_docs:
                log_doc = sql_docs[confirmation]
                logged = {(r["token"], r["block_number"], r["tx_hash"]):log_doc["result_id"]
                          for r in log_doc["result"]["rows"]}
        for row in rows:
            token, tx = row["token"], row["tx_hash"]
            log_ref = logged.get((token, row["block_number"], tx))
            if token in tokens and log_ref:
                origins[(network, token)].append(dict(time=row["issued_at"], tx=tx, block=row["block_number"],
                                                      receipts=[doc["result_id"], log_ref]))
                continue
            pair = transactions.get((network, tx))
            if token not in tokens or not pair:
                continue
            rc, ref = pair
            block = row["block_number"]
            if int(rc["blockNumber"], 16) != block:
                continue
            refs = [doc["result_id"], ref]
            if not confirms_contract(rc, token):
                before = code_at_block.get((network, token, block - 1))
                after = code_at_block.get((network, token, block))
                if not (before and before[0] == "0x" and after and re.fullmatch(r"0x(?:[0-9a-fA-F]{2})+", after[0])):
                    continue
                refs.extend((before[1], after[1]))
            origins[(network, token)].append(dict(time=row["issued_at"], tx=tx, block=block, receipts=refs))
    return origins, confirmations

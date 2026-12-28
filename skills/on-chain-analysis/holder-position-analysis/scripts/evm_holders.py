"""Read up to 100 holders per cutoff and replay previously saved full snapshots."""
from datetime import date
import re

DATASET = "onchain:holders:evm_holder_page"
PAGE_SIZE = 100
ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
CHAINS = {
    1: ("eth", "ethereum", "eth-mainnet"), 8453: ("base", "base-mainnet"),
    56: ("bsc", "bnb-smart-chain", "bsc-mainnet"), 137: ("polygon_pos", "polygon", "matic-mainnet"),
    10: ("optimism", "optimism-mainnet"), 100: ("xdai", "gnosis", "gnosis-mainnet"),
}


def ordered_cutoffs(scope, field):
    middle = scope.get("intermediate_cutoffs", [])
    if not isinstance(middle, list):
        raise ValueError("Supply intermediate_cutoffs as an ordered array.")
    values = [scope.get("reference_" + field), *middle, scope.get("target_" + field)]
    if field == "date":
        for value in values:
            if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                raise ValueError("Supply ISO calendar dates for all cutoffs.")
            date.fromisoformat(value)
    elif any(type(value) is not int or value <= 0 for value in values):
        raise ValueError("Supply positive integer slots or block heights for all cutoffs.")
    if any(left >= right for left, right in zip(values, values[1:])):
        raise ValueError("All cutoffs must be strictly increasing.")
    return values


def prepare(scope, page_number=0):
    network = str(scope.get("network", "")).strip().lower()
    chain = next((n for n, aliases in CHAINS.items() if network in (*aliases, str(n))), None)
    if chain is None:
        raise ValueError("Historical holders support Solana, Ethereum, Base, BNB Smart Chain, Polygon PoS, Optimism and Gnosis mainnets.")
    token = scope.get("token")
    if not isinstance(token, str) or not ADDRESS.fullmatch(token):
        raise ValueError("Supply a verified ERC-20 contract address.")
    if type(page_number) is not int or page_number != 0:
        raise ValueError("Request page zero only, with a limit of 100 holders per cutoff.")
    if any(k in scope for k in ("reference_date", "target_date")):
        if any(k in scope for k in ("reference_block", "target_block")):
            raise ValueError("Use either calendar dates or block heights throughout.")
        cutoffs = ordered_cutoffs(scope, "date")
        selector = "date"
    else:
        cutoffs = ordered_cutoffs(scope, "block")
        selector = "block_height"
    return {str(c): {"holders": dict(method="rest", dataset_id=DATASET, as_file=True,
                                     params={"chain_id": chain, "token_address": token.lower(),
                                             selector: c, "page_number": 0, "limit": PAGE_SIZE})} for c in cutoffs}


def atomic(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value):
        raise ValueError("Expected an exact nonnegative atomic balance.")
    return int(value)


class HolderPages:
    def __init__(self, params):
        self.params = params
        self.owners = {}
        self.supply_values = set()
        self.decimal_values = set()
        self.evidence = {}
        self.block = params.get("block_height")
        self.count = None
        self.page_size = None
        self.has_more = None
        self.row_count = 0

    def add(self, doc):
        params = doc.get("params", {})
        number = params.get("page_number", 0)
        expected = {**self.params, "page_number": number}
        normalized = {"page_number": 0, "limit": PAGE_SIZE, **params}
        if (doc.get("dataset_id") != DATASET or doc.get("method", "rest") != "rest"
                or type(number) is not int or number < 0 or number in self.evidence
                or normalized != expected):
            raise ValueError("Unexpected or duplicate historical EVM holder receipt.")
        result = doc["result"]
        paging, rows = result["pagination"], result["holders"]
        total = paging["total_count"]
        size, more = paging["page_size"], paging["has_more"]
        if (result["chain_id"] != params["chain_id"] or result["token_address"] != params["token_address"]
                or paging["page_number"] != number or size not in (PAGE_SIZE, 1000)
                or self.page_size not in (None, size) or type(more) is not bool or len(rows) > size
                or (size == PAGE_SIZE and number != 0) or (size == 1000 and ("limit" in params or total is None))
                or (more and len(rows) != size)):
            raise ValueError("Holder page metadata or row count contradicts the request.")
        if total is not None and (type(total) is not int or total < 0 or self.count not in (None, total)
                or number > max(0, (total - 1) // size) or more != ((number + 1) * size < total)
                or len(rows) != min(size, total - number * size)):
            raise ValueError("Holder total disagrees with the returned page.")
        self.evidence[number] = doc.get("result_id")
        self.count = total
        self.page_size, self.has_more = size, more
        self.row_count += len(rows)
        for row in rows:
            address = row["address"]
            if not isinstance(address, str) or not ADDRESS.fullmatch(address) or address.lower() in self.owners:
                raise ValueError("Invalid or duplicate EVM holder address in this snapshot.")
            self.owners[address.lower()] = atomic(row["balance"])
            block = row["block_height"]
            if type(block) is not int or block < 1 or self.block not in (None, block):
                raise ValueError("Holder row does not match its historical block.")
            self.block = block
            if row["total_supply"] is not None:
                self.supply_values.add(atomic(row["total_supply"]))
            decimals = row["contract_decimals"]
            if decimals is not None:
                if type(decimals) is not int or not 0 <= decimals <= 255:
                    raise ValueError("Invalid ERC-20 decimals.")
                self.decimal_values.add(decimals)

    def snapshot(self):
        required = None
        if self.page_size == PAGE_SIZE:
            required = 1
            complete = not self.has_more
        elif self.count is not None:
            required = max(1, (self.count + self.page_size - 1) // self.page_size)
            complete = len(self.evidence) == required
        else:
            complete = False
        for address in [k for k, v in self.owners.items() if v == 0]:
            del self.owners[address]
        out = dict(block_height=self.block, requested_date=self.params.get("date"), pages_received=len(self.evidence),
                   pages_required=required, reported_row_count=self.count, observed_owner_count=len(self.owners),
                   holder_count=None, provider_holder_count=self.count,
                   holder_count_source=("GoldRush" if self.page_size == PAGE_SIZE else
                                        "complete_owner_balances" if self.evidence else None),
                   token_decimals=next(iter(self.decimal_values)) if len(self.decimal_values) == 1 else None,
                   returned_row_count=self.row_count if self.evidence else None, total_supply=None, gaps=[])
        if len(self.supply_values) == 1 and len(self.decimal_values) <= 1:
            out["total_supply"] = dict(raw=str(next(iter(self.supply_values))),
                                       decimals=next(iter(self.decimal_values), None), block_height=self.block)
        else:
            out["gaps"].append("A consistent historical ERC-20 supply is unavailable.")
        if self.page_size == PAGE_SIZE:
            out["holder_count"] = self.count
        if self.page_size == PAGE_SIZE and self.has_more:
            out["returned_holders"] = [
                dict(address=address, balance_raw=str(amount))
                for address, amount in sorted(self.owners.items(), key=lambda item: (-item[1], item[0]))
            ]
            out["gaps"].append("Only the first 100 holders were requested. Global ranks and full-population turnover are unverified.")
        elif not complete:
            out["gaps"].append("A complete saved holder snapshot is unavailable.")
        elif not self.owners:
            out["gaps"].append("The empty provider result has no holder row to verify the historical block or token.")
        return out, self.owners if complete and (self.owners or self.count) else None

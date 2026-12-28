"""Screen one token's ranked public traders without conflating realized and open gains."""
import argparse
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json
import re

from skill_inputs import read_input


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse_address(value, chain):
    pattern = r"[1-9A-HJ-NP-Za-km-z]{32,44}" if chain == "solana" else r"0x[0-9a-fA-F]{40}"
    require(isinstance(value, str) and re.fullmatch(pattern, value), "Expected a full chain address")
    return value if chain == "solana" else value.lower()


def money(value, signed=False):
    if value is None:
        return None
    require(type(value) in (str, int, float), "Unexpected USD value")
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid amount") from exc
    require(n.is_finite() and (signed or n >= 0), "Invalid amount")
    return n


def screen(arg, chain, token):
    doc = read_input(arg, dataset="onchain:trades_liquidity_events:top_traders")
    p, result = doc["params"], doc["result"]
    require(doc["result_id"] and not any(x.get(k) for x in (doc, result)
             for k in ("error", "errors", "partial", "truncated")) and
            doc.get("full_result_included") is not False, "Use a complete saved page")
    token = parse_address(token, chain)
    require(p["chain"] == chain and token == parse_address(p["token_address"], chain)
            and p.get("order_by", "profit") == "profit", "Wrong network, token or ordering")
    rows = result["traders"]
    cap = p.get("limit", 20)
    require(type(cap) is int and isinstance(rows, list) and len(rows) <= cap and 1 <= cap <= 50,
            "Invalid page size")
    if "row_count" in doc:
        require(type(doc["row_count"]) is int and doc["row_count"] == len(rows), "Incomplete trader list")
    stamp = doc["saved_at"]
    require(datetime.fromisoformat(stamp.replace("Z", "+00:00")).utcoffset() is not None,
            "Missing receipt time zone")
    accounts, selected = set(), []
    missing = 0
    for rank, row in enumerate(rows, 1):
        wallet = parse_address(row["wallet_address"], chain)
        require(wallet not in accounts, "Duplicate address. Review the original page.")
        accounts.add(wallet)
        realized = money(row.get("realized_profit_usd"), True)
        if realized is None:
            missing += 1
        elif realized > 0:
            selected.append(dict(address=wallet, row=rank, realized_usd=realized,
                                 unrealized_usd=money(row.get("unrealized_profit_usd"), True),
                                 purchases_usd=money(row.get("bought_usd"))))
    selected.sort(key=lambda x: (-x["realized_usd"], x["row"]))
    purchases = [x["purchases_usd"] for x in selected]
    total = sum(purchases) if purchases and None not in purchases else None
    return dict(receipt=doc["result_id"], saved_at=stamp, chain=chain, token=token,
                requested_limit=cap, rows=len(rows), missing_realized=missing,
                positive_count=len(selected), nonpositive_count=len(rows)-missing-len(selected),
                missing_selected_purchases=purchases.count(None), selected_purchases_usd=total,
                largest_purchase_share_pct=100 * max(purchases) / total if total else None,
                selection=selected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arg")
    parser.add_argument("--chain", required=True, choices=["solana", "ethereum", "base", "bsc", "arbitrum"])
    parser.add_argument("--token", required=True)
    print(json.dumps(screen(**vars(parser.parse_args())), default=str, allow_nan=False))

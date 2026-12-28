"""Audit the priced and unpriced holdings on one observed EVM wallet page."""
import argparse
from datetime import datetime
from decimal import Decimal, localcontext
import json
import re

from skill_inputs import read_input


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def address(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value), "Use a complete EVM address")
    return value.lower()


def number(value):
    if value is None:
        return None
    result = Decimal(str(value))
    require(result.is_finite() and result >= 0, "Invalid nonnegative amount")
    return result


def instant(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "Timestamp needs a UTC offset")
    return stamp


def balances(doc, network, owner, as_of):
    require(doc["dataset_id"].removeprefix("data:") == "onchain:wallets:balances", "Expected wallet balances")
    p, data = doc["params"], doc["result"]
    for section in (doc, data, data.get("meta", {})):
        require(not any(section.get(k) for k in ("error", "partial", "truncated")), "Incomplete saved page")
    owner = address(owner)
    require(p["networks"] == network and "," not in network and address(p["address"]) == owner,
            "Select one matching wallet and one network")
    summary, = data["summary"]
    if summary.get("wallet_address") is not None:
        require(address(summary["wallet_address"]) == owner, "Wallet summary mismatch")
    group, = data["networks"]
    require(group["network"] == network, "Network summary mismatch")
    updated = group.get("last_updated_at")
    retrieved = doc.get("saved_at") or doc.get("queried_at")
    require(updated and instant(updated) <= instant(retrieved), "Missing or future network update")
    require(not as_of or instant(updated) == instant(as_of), "Snapshot does not match the specified time")
    seen = set()
    rows = []
    for row in data["balances"]:
        require(row["network"] == network, "Mixed networks")
        key = "native" if row.get("token_type") == "native" else address(row.get("address"))
        require(key not in seen, "Duplicate network and token identity")
        seen.add(key)
        price, value = number(row.get("price_usd")), number(row.get("value_usd"))
        units = number(row.get("balance"))
        raw, decimals = row.get("balance_raw"), row.get("decimals")
        if raw is not None and decimals is not None:
            require(isinstance(raw, str) and re.fullmatch("[0-9]+", raw)
                    and type(decimals) is int and 0 <= decimals <= 255, "Invalid unit scale")
            scaled = Decimal(raw).scaleb(-decimals)
            require(units is None or scaled == units, "Raw and displayed balances disagree")
            units = scaled
        priced = price is not None and value is not None
        rows.append(dict(asset=key, symbol=row.get("symbol"), units=units, price_usd=price,
                         value_usd=value, priced=priced,
                         reported_minus_product_usd=value - units * price if priced and units is not None else None))
    total = summary.get("total_holdings")
    require(total is None or type(total) is int and total >= len(rows), "Inconsistent holdings count")
    require(len(rows) <= p.get("per_page", 50) and p.get("page", 1) >= 1, "Invalid page")
    priced = [row for row in rows if row["priced"]]
    subtotal = sum(r["value_usd"] for r in priced) if priced else None
    info = dict(result_id=doc.get("result_id"), scope="one_received_wallet_page", network=network,
                wallet=owner, updated_at=updated, retrieved_at=retrieved, page=p.get("page", 1),
                received=len(rows), priced=len(priced), page_priced_usd=subtotal,
                matching_holdings_reported=total,
                matching_usd_reported=number(summary.get("total_value_usd")),
                missing_price_count=sum(row["price_usd"] is None for row in rows),
                missing_value_count=sum(row["value_usd"] is None for row in rows))
    return info, rows


def analyze(args, doc):
    info, rows = balances(doc, args.network, args.owner, args.as_of)
    subtotal = info["page_priced_usd"]
    ordered = sorted(rows, key=lambda r: (not r["priced"], -(r["value_usd"] or 0), r["asset"]))
    for row in ordered:
        row["page_weight_pct"] = 100 * row["value_usd"] / subtotal if row["priced"] and subtotal else None
    top_three = sum(row["value_usd"] for row in ordered[:3] if row["priced"])
    return dict(**info, positions=ordered,
                missing_price_pct=Decimal(100) * info["missing_price_count"] / len(rows) if rows else None,
                top_three_pct=100 * top_three / subtotal if subtotal else None,
                status="observed_page" if info["priced"] else "no_priced_positions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--network", required=True)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--as-of")
    args = parser.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 100
            out = analyze(args, read_input(args.receipt))
            print(json.dumps(out, default=str, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError) as exc:
        parser.error(str(exc))

"""Measure a fixed-quantity price shock within one dated EVM wallet page."""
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


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate shock key")
    return obj


def analyze(args, doc):
    network, _, owner = args.member.partition(":")
    info, rows = balances(doc, network, owner, args.as_of)
    requested = json.loads(args.shocks, object_pairs_hook=unique)
    require(isinstance(requested, dict) and requested, "Supply nonempty shocks")
    shocks = {}
    for asset, value in requested.items():
        key = asset if asset == "native" else address(asset)
        require(key not in shocks and isinstance(value, str)
                and re.fullmatch(r"-?[0-9]{1,40}(\.[0-9]{1,36})?", value)
                and Decimal(value) >= -1, "Use unique assets and decimal fraction strings of at least -1")
        shocks[key] = Decimal(value)
    subtotal = info["page_priced_usd"]
    require(subtotal is not None and subtotal > 0, "Need a positive priced page")
    panel = {row["asset"]: row for row in rows if row["priced"]}
    require(shocks.keys() <= panel.keys(), "A selected exposure is missing or unpriced")
    require(args.others_flat or shocks.keys() == panel.keys(), "Supply all shocks or specify --others-flat")
    impacts = []
    for asset, row in panel.items():
        value, shock = row["value_usd"], shocks.get(asset, Decimal(0))
        impacts.append(dict(asset=asset, symbol=row["symbol"], value_usd=value,
                            page_weight_pct=100 * value / subtotal, shock=shock, impact_usd=value * shock))
    change = sum(r["impact_usd"] for r in impacts)
    return dict(**info, others_flat=args.others_flat, shocked=impacts, impact_usd=change,
                change_pct=100 * change / subtotal, stressed_page_usd=subtotal + change,
                hhi=sum((r["value_usd"] / subtotal) ** 2 for r in impacts),
                excluded=[r["asset"] for r in rows if not r["priced"]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--member", required=True, help="Network and wallet in NETWORK:ADDRESS form")
    parser.add_argument("--as-of")
    parser.add_argument("--shocks", required=True)
    parser.add_argument("--others-flat", action="store_true")
    args = parser.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 100
            out = analyze(args, read_input(args.receipt))
            print(json.dumps(out, default=str, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError) as exc:
        parser.error(str(exc))

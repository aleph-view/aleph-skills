"""Reconcile visible signed token profit to reported all-time wallet totals."""
import argparse
from decimal import Decimal, localcontext
from datetime import datetime
import json
import re

from skill_inputs import read_input


def require(ok, message):
    if not ok:
        raise ValueError(message)


def address(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value), "Use a complete EVM address")
    return value.lower()


def money(value):
    if value is None:
        return None
    number = Decimal(str(value))
    require(number.is_finite(), "Invalid dollar amount")
    return number


def difference(a, b):
    return a - b if a is not None and b is not None else None


def leg(kind, rows, summary, network):
    key = kind + "_pnl_usd"
    total = money(summary.get("total_" + key))
    reported = money(network.get(key))
    available = [row for row in rows if row[kind] is not None and row["asset"] is not None]
    ordered = sorted(available, key=lambda r: (-r[kind], r["asset"]))
    visible = sum(row[kind] for row in available) if available else None

    def contributor(row):
        return dict(asset=row["asset"], symbol=row["symbol"], amount_usd=row[kind])

    return dict(summary_usd=total, network_usd=reported, summary_minus_network_usd=difference(total, reported),
                observed_usd=visible, observed_rows=len(available),
                missing_amounts=sum(row[kind] is None for row in rows),
                unattributed_usd=difference(total, visible),
                largest_gain=contributor(ordered[0]) if ordered and ordered[0][kind] > 0 else None,
                largest_loss=contributor(ordered[-1]) if ordered and ordered[-1][kind] < 0 else None)


def analyze(doc, args):
    require(doc["dataset_id"].removeprefix("data:") == "onchain:wallets:pnl", "Expected a wallet PnL page")
    p, result = doc["params"], doc["result"]
    for part in (doc, result, result.get("meta", {})):
        require(not any(part.get(k) for k in ("error", "truncated", "partial")), "Incomplete saved page")
    scope, _, owner = args.member.partition(":")
    owner = address(owner)
    require(scope == p["networks"] and "," not in scope and owner == address(p["address"]),
            "Choose a matching wallet and one network")
    summary, = result["summary"]
    if summary.get("wallet_address") is not None:
        require(address(summary["wallet_address"]) == owner, "Wallet summary mismatch")
    group, = result["networks"]
    require(group["network"] == scope, "Unexpected network summary")
    retrieved = doc.get("saved_at") or doc.get("queried_at")
    require(datetime.fromisoformat(retrieved.replace("Z", "+00:00")).utcoffset() is not None,
            "Retrieval time needs a UTC offset")
    rows, seen = [], set()
    for row in result["token_stats"]:
        require(row["network"] == scope, "Mixed networks")
        token = address(row["address"]) if row.get("address") else None
        if token is not None:
            require(token not in seen, "Repeated contract")
            seen.add(token)
        rows.append(dict(asset=token, symbol=row.get("symbol"), realized=money(row.get("realized_pnl_usd")),
                         unrealized=money(row.get("unrealized_pnl_usd"))))
    total = summary.get("total_tokens")
    require(total is None or type(total) is int and total >= len(rows), "Inconsistent reported token count")
    require(len(rows) <= p.get("per_page", 100) and p.get("page", 1) >= 1, "Invalid page")
    realized = leg("realized", rows, summary, group)
    unrealized = leg("unrealized", rows, summary, group)
    r, u = realized["summary_usd"], unrealized["summary_usd"]
    return dict(result_id=doc.get("result_id"), retrieved_at=retrieved, period="all_available_history",
                wallet=owner, network=scope, page=p.get("page", 1), page_rows=len(rows),
                matching_tokens=total, network_tokens=group.get("tokens"), unmatched_identity=len(rows)-len(seen),
                realized=realized, unrealized=unrealized,
                reported_components_sum_usd=r+u if r is not None and u is not None else None, tokens=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--member", required=True, help="Network and wallet in NETWORK:ADDRESS form")
    args = parser.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 100
            print(json.dumps(analyze(read_input(args.receipt), args), default=str, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError) as exc:
        parser.error(str(exc))

"""Compare funding indicators for two perpetual contracts on one or two saved pages."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import sys

from skill_inputs import data_directory, read_input


def require(condition, message):
    if not condition:
        raise ValueError(message)


def instant(text):
    value = datetime.fromisoformat(text)
    require(value.utcoffset() is not None, "Specify a time zone")
    return value.astimezone(timezone.utc)


def number(value):
    require(type(value) in (int, float), "Missing or invalid funding indicator")
    amount = Decimal(str(value))
    require(amount.is_finite() and abs(amount.as_tuple().exponent) <= 60, "Invalid decimal")
    return amount


def sign(value):
    return "positive" if value > 0 else "negative" if value < 0 else "zero"


def snapshot(value, cutoff, folder=None):
    doc = read_input(value, folder)
    require(doc["dataset_id"] == "market.derivatives.tickers" and doc["result_id"],
            "Use an original saved derivatives ticker page")
    result = doc["result"]
    require(instant(doc["saved_at"]) <= cutoff, "Snapshot after cutoff")
    require(not any(obj.get(key) for obj in (doc, result)
                    for key in ("error", "partial", "truncated", "has_more")), "Incomplete delivery")
    rows = result["tickers"]
    require(rows and isinstance(rows, list) and doc.get("row_count", len(rows)) == len(rows),
            "Empty or inconsistent ticker page")
    return doc


def recent(epoch, saved, age):
    return type(epoch) in (int, float) and 0 <= saved - epoch <= age


def indicators(doc, args):
    """Keep the original source units and separate the two trade clocks."""
    params = doc["params"]
    rows = doc["result"]["tickers"]
    require(params["contract_type"] == "perpetual" and params["page"] > 0
            and params["coin_ids"] == args.coin and 0 < len(rows) <= params["per_page"],
            "Expected one coin's perpetual ticker page")
    saved = instant(doc["saved_at"]).timestamp()
    legs = []
    for venue, symbol in zip(args.venues, args.symbols):
        matches = [(i, r) for i, r in enumerate(rows)
                   if (r["exchange_id"], r["symbol"]) == (venue, symbol)]
        require(len(matches) == 1, "Missing or duplicate exchange contract")
        index, row = matches[0]
        require((row["coin_id"], row["index_id"], row["contract_type"]) == (args.coin, args.base, "perpetual")
                and row.get("expired_at") is None and not row.get("rwa_id"), "Wrong ticker identity")
        traded = row["last_traded_at"]
        require(recent(traded, saved, args.max_age), "Stale or future trade")
        rate = number(row["funding_rate"])
        legs.append(dict(venue=venue, symbol=symbol, row_index=index, last_trade=traded,
                         trade_age_seconds=round(saved - traded, 6),
                         funding_indicator=str(rate), sign=sign(rate)))
    skew = abs(legs[0]["last_trade"] - legs[1]["last_trade"])
    require(skew <= args.max_skew, "Trade clocks too far apart")
    return dict(receipt=doc["result_id"], saved_at=doc["saved_at"], page=params["page"],
                rows=len(rows), legs=legs, trade_skew_seconds=skew, signs_agree=legs[0]["sign"] == legs[1]["sign"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--venues", nargs=2, required=True)
    parser.add_argument("--symbols", nargs=2, required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--max-age", type=int, required=True)
    parser.add_argument("--max-skew", type=int, required=True)
    parser.add_argument("--previous")
    args = parser.parse_args()
    cutoff = instant(args.as_of)
    require(args.max_age >= 0 and args.max_skew >= 0 and len(set(v.casefold() for v in args.venues)) == 2
            and all(t and t.strip() == t and t.isprintable() for t in [args.coin, args.base, *args.venues, *args.symbols]),
            "Verify the two distinct venues and contract keys")
    doc = snapshot(args.receipt, cutoff)
    out = dict(coin=args.coin, base=args.base, as_of=cutoff.isoformat(), max_trade_age_seconds=args.max_age,
               settlement_signs_agree=None, account_payment=None)
    now = indicators(doc, args)
    out.update(status="indicators_only", current=now, max_trade_skew_seconds=args.max_skew)
    if args.previous:
        old = snapshot(args.previous, cutoff, data_directory(args.receipt))
        require(old["params"] == doc["params"] and instant(old["saved_at"]) < instant(doc["saved_at"]),
                "Need an earlier matching ticker selection")
        prior = indicators(old, args)
        require(all(a["last_trade"] < b["last_trade"] for a, b in zip(prior["legs"], now["legs"])),
                "Trade clocks must advance")
        pairs = list(zip(prior["legs"], now["legs"]))
        out.update(previous=prior,
                   elapsed_seconds=(instant(doc["saved_at"]) - instant(old["saved_at"])).total_seconds(),
                   changed_sign=[a["sign"] != b["sign"] for a, b in pairs],
                   reversed=[{a["sign"], b["sign"]} == {"positive", "negative"} for a, b in pairs])
    return out


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except (ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, ArithmeticError) as error:
        reason = str(error) if type(error) is ValueError else "Missing or invalid evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

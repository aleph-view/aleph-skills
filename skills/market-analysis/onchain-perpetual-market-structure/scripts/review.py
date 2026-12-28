"""Check one Hyperliquid perpetual's last price against a band around its reported index."""
import argparse
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json

from skill_inputs import read_input


def decimal(value, allow_string=False):
    if type(value) in (int, float) or (allow_string and isinstance(value, str)):
        try:
            n = Decimal(str(value))
        except InvalidOperation:
            return None
        if n.is_finite():
            return n
    return None


def select(doc, coin, symbol):
    params, result = doc["params"], doc["result"]
    rows = result["tickers"]
    source = doc["dataset_id"].removeprefix("data:")
    exchange_page = source == "market.derivatives.exchange_details"
    if exchange_page:
        if params.get("id") != "hyperliquid" or params.get("include_tickers") != "unexpired":
            raise ValueError("Use the unexpired Hyperliquid ticker response")
        exchange, = result["exchanges"]
        if exchange["name"].strip().lower() not in ("hyperliquid", "hyperliquid (futures)"):
            raise ValueError("Unconfirmed exchange identity")
    elif source == "market.derivatives.tickers":
        if params.get("coin_ids") != coin or params.get("contract_type") != "perpetual":
            raise ValueError("Request one coin and perpetual instruments")
        if doc.get("row_count", len(rows)) != len(rows):
            raise ValueError("Incomplete ticker page")
    else:
        raise ValueError("Use a derivatives ticker or exchange page")
    matches = [(i, r) for i, r in enumerate(rows, 1)
               if (exchange_page or r.get("exchange_id") == "hyperliquid") and
               r.get("symbol") == symbol and r.get("contract_type") == "perpetual"]
    if len(matches) != 1:
        raise ValueError("No unique Hyperliquid perpetual for the requested symbol")
    pos, row = matches[0]
    base = row.get("base") if exchange_page else row.get("index_id")
    quote = row.get("target") if exchange_page else "USD"
    if (row.get("coin_id") != coin or row.get("rwa_id") or row.get("expired_at") is not None or
            not base or quote != "USD" or symbol != base + "-USD"):
        raise ValueError("Check the coin, native USD symbol, benchmark and expiry")
    if exchange_page:
        fields = dict(price="last", trade="last_traded", spread="bid_ask_spread", basis="index_basis_percentage")
    else:
        fields = dict(price="price", trade="last_traded_at", spread="spread", basis="basis")
    return pos, row, base, fields


def review(doc, coin, symbol, age_s, band_bps):
    if (not coin or "," in coin or not symbol or ":" in symbol or age_s <= 0 or
            not band_bps.is_finite() or not 0 < band_bps < 10000):
        raise ValueError("Use one exact instrument, positive age and band between zero and 10000 bp")
    if (any(part.get(k) for part in (doc, doc["result"]) for k in ("partial", "truncated", "error")) or
            doc.get("full_result_included") is False):
        raise ValueError("Use a complete saved response")
    stamp = doc.get("saved_at") or doc.get("queried_at")
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if when.utcoffset() is None:
        raise ValueError("Receipt time requires a UTC offset")
    pos, row, base, fields = select(doc, coin, symbol)
    traded = decimal(row.get(fields["trade"]))
    if traded is None or traded <= 0 or not 0 <= int(when.timestamp()) - traded <= age_s:
        raise ValueError("Last trade is stale, future or undated")
    last = decimal(row.get(fields["price"]), allow_string=True)
    index = decimal(row.get("index"))
    if last is None or index is None or min(last, index) <= 0:
        raise ValueError("Positive contract and reference prices are required")
    gap = 10000 * (last - index) / index
    radius = band_bps * index / 10000
    spread = decimal(row.get(fields["spread"]))
    return dict(result_id=doc["result_id"], source_row=pos, venue="hyperliquid", coin_id=coin,
                symbol=symbol, base=base, quote="USD", retrieved_at=stamp, last_traded=traded,
                trade_age_s=int(when.timestamp()) - traded, max_trade_age_s=age_s,
                price=last, index=index, price_minus_index=last-index, premium_bps=gap,
                band_bps=band_bps, lower=index-radius, upper=index+radius,
                inside_index_band=abs(last-index) <= radius, basis_field=fields["basis"],
                reported_basis=decimal(row.get(fields["basis"])),
                spread_source_units=spread if spread is not None and spread >= 0 else None,
                book_depth_available=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--age-s", type=int, default=3600)
    parser.add_argument("--band-bps", default="20")
    args = parser.parse_args()
    try:
        out = review(read_input(args.receipt), args.coin, args.symbol, args.age_s, Decimal(args.band_bps))
        print(json.dumps(out, default=str, allow_nan=False))
    except (ArithmeticError, AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Check the receipt, selection, prices and clocks"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()

"""Rank the unexpired Hyperliquid perpetuals in one saved exchange response."""
import argparse
from collections import Counter
from datetime import datetime
from decimal import Decimal, InvalidOperation
import json

from skill_inputs import read_input


def number(value, signed=False):
    if type(value) in (int, float, str):
        try:
            n = Decimal(str(value))
        except InvalidOperation:
            return None
        if n.is_finite() and (signed or n >= 0):
            return n
    return None


def screen(doc, top, age_s, include_builders=False):
    params, result = doc["params"], doc["result"]
    if params.get("id") != "hyperliquid" or params.get("include_tickers") != "unexpired":
        raise ValueError("Use the unexpired Hyperliquid ticker response")
    exchange, = result["exchanges"]
    if exchange["name"].strip().lower() not in ("hyperliquid", "hyperliquid (futures)"):
        raise ValueError("Unconfirmed exchange identity")
    stamp = doc.get("saved_at") or doc.get("queried_at")
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if when.utcoffset() is None or top < 1 or age_s < 1:
        raise ValueError("Use a dated receipt and positive limits")
    at = int(when.timestamp())
    rows = result["tickers"]
    if (not isinstance(rows, list) or any(part.get(k) for part in (doc, result)
                                        for k in ("partial", "truncated", "error")) or
            doc.get("full_result_included") is False):
        raise ValueError("A full ticker response is required")
    board, seen, excluded = [], set(), Counter()
    for pos, row in enumerate(rows, 1):
        symbol = row.get("symbol")
        if (row.get("contract_type") != "perpetual" or row.get("expired_at") is not None or
                not isinstance(symbol, str) or not symbol.strip()):
            excluded["outside_perpetuals"] += 1
            continue
        if ":" in symbol and not include_builders:
            excluded["builder_prefixed"] += 1
            continue
        if symbol in seen:
            raise ValueError("Duplicate exchange symbol")
        seen.add(symbol)
        traded = number(row.get("last_traded"))
        if traded is None or traded <= 0 or not 0 <= at - traded <= age_s:
            excluded["stale_future_or_undated"] += 1
            continue
        usd = row.get("converted_volume")
        volume = number(usd.get("usd")) if isinstance(usd, dict) else None
        board.append(dict(symbol=symbol, base=row.get("base"), target=row.get("target"),
                          coin_id=row.get("coin_id"), rwa_id=row.get("rwa_id"),
                          source_row=pos, last_traded=traded, funding_rate=number(row.get("funding_rate"), True),
                          oi_usd=number(row.get("open_interest_usd")), volume_24h_usd=volume))
    summaries, leaders = {}, {}
    for metric in ("oi_usd", "volume_24h_usd"):
        ranked = sorted((r for r in board if r[metric] is not None), key=lambda r: (-r[metric], r["symbol"]))
        total = sum((r[metric] for r in ranked), Decimal(0))
        for rank, r in enumerate(ranked, 1):
            r[metric + "_rank"] = rank
            r[metric + "_share_pct"] = 100 * r[metric] / total if total else None
        summaries[metric] = dict(valid=len(ranked), missing=len(board) - len(ranked),
                                 total=total if ranked else None, cutoff_tie=len(ranked) > top and
                                 ranked[top-1][metric] == ranked[top][metric])
        leaders[metric] = ranked[:top]
    oi, volume = leaders["oi_usd"], leaders["volume_24h_usd"]
    both = {r["symbol"] for r in oi if r["oi_usd"] > 0} & {r["symbol"] for r in volume if r["volume_24h_usd"] > 0}
    return dict(result_id=doc["result_id"], venue=params["id"], retrieved_at=stamp, max_trade_age_s=age_s,
                listed_perpetuals=exchange.get("number_of_perpetual_pairs"), returned_tickers=len(rows),
                include_builders=include_builders, builder_symbols=sum(":" in r["symbol"] for r in board),
                eligible=len(board), exclusions=dict(excluded), metrics=summaries, top=top,
                top_oi=oi, top_volume=volume, overlap=sorted(both) if oi and volume else None,
                negative_among_top_oi=[r["symbol"] for r in oi if r["funding_rate"] is not None and
                                       r["funding_rate"] < 0],
                missing_rate_among_top_oi=[r["symbol"] for r in oi if r["funding_rate"] is None])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exchange")
    parser.add_argument("--top", default=3, type=int)
    parser.add_argument("--age-s", type=int, default=3600)
    parser.add_argument("--include-builders", action="store_true")
    args = parser.parse_args()
    return screen(read_input(args.exchange, dataset="market.derivatives.exchange_details"),
                  args.top, args.age_s, args.include_builders)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), default=str, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, ArithmeticError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Check the venue, time and full ticker page"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        raise SystemExit(2) from None

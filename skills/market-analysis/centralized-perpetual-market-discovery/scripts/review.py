"""Rank perpetual contracts in one saved page for a fixed set of centralized venues."""
import argparse
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal

from skill_inputs import read_input

VENUES = ("bybit", "bitget_futures", "huobi_dm")


def numeric(value):
    if type(value) in (int, float):
        n = Decimal(str(value))
        if n.is_finite():
            return n
    return None


def screen(doc, coin, venues, top, age_s):
    if not (coin and "," not in coin and venues and set(venues) <= set(VENUES) and
            len(set(venues)) == len(venues) and top > 0 and age_s > 0):
        raise ValueError("Specify one coin, distinct supported venues and positive limits")
    p = doc["params"]
    if (p.get("coin_ids") != coin or p.get("contract_type") != "perpetual" or
            p.get("order") != "open_interest_desc" or p.get("page", 1) != 1):
        raise ValueError("Expected the first perpetual OI page for the specified coin")
    saved = doc.get("saved_at") or doc.get("queried_at")
    clock = datetime.fromisoformat(saved.replace("Z", "+00:00"))
    if clock.utcoffset() is None:
        raise ValueError("Receipt clock requires a UTC offset")
    at = int(clock.timestamp())
    rows = doc["result"]["tickers"]
    cap = p.get("per_page", 100)
    if (not isinstance(rows, list) or type(cap) is not int or not 1 <= cap <= 250 or
            len(rows) > cap or doc.get("row_count", len(rows)) != len(rows) or
            any(part.get(k) for part in (doc, doc["result"]) for k in ("error", "truncated", "partial"))):
        raise ValueError("Use a complete saved page")
    excluded, seen, ranked = Counter(), set(), []
    for position, row in enumerate(rows, 1):
        venue, symbol = row.get("exchange_id"), row.get("symbol")
        if venue not in venues:
            excluded["outside_venues"] += 1
            continue
        if (row.get("coin_id") != coin or row.get("rwa_id") or row.get("contract_type") != "perpetual"
                or row.get("expired_at") is not None or not isinstance(symbol, str) or not symbol.strip()):
            excluded["unverified_contract"] += 1
            continue
        key = (venue, symbol)
        if key in seen:
            raise ValueError("Duplicate contract on the selected page")
        seen.add(key)
        trade = numeric(row.get("last_traded_at"))
        if trade is None or trade <= 0 or not 0 <= at - trade <= age_s:
            excluded["stale_future_or_undated"] += 1
            continue
        oi = numeric(row.get("open_interest"))
        if oi is None or oi < 0:
            excluded["unusable_open_interest"] += 1
            continue
        rate = numeric(row.get("funding_rate"))
        ranked.append(dict(exchange_id=venue, symbol=symbol, source_row=position,
                           last_traded_at=trade, open_interest=oi, funding_rate=rate,
                           funding_sign=None if rate is None else (rate > 0) - (rate < 0)))
    ranked.sort(key=lambda r: (-r["open_interest"], r["exchange_id"], r["symbol"]))
    selected = ranked[:top]
    return dict(result_id=doc["result_id"], coin_id=coin, retrieved_at=saved, max_trade_age_s=age_s,
                venues=venues, rows=len(rows), full_page=len(rows) == cap, excluded=dict(excluded),
                venues_without_eligible_rows=sorted(set(venues) - {r["exchange_id"] for r in ranked}),
                eligible=len(ranked), missing_rates=sum(r["funding_rate"] is None for r in ranked),
                top=top, ranking=selected, cutoff_tie=len(ranked) > top and
                ranked[top]["open_interest"] == ranked[top - 1]["open_interest"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tickers")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--venue", choices=VENUES, action="append")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--age-s", type=int, default=300)
    a = parser.parse_args()
    doc = read_input(a.tickers, dataset="market.derivatives.tickers")
    return screen(doc, a.coin, a.venue or VENUES, a.top, a.age_s)


if __name__ == "__main__":
    print(json.dumps(main(), default=str, allow_nan=False))

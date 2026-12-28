"""Validate one coin's first perpetual ticker page and retain identified venue observations."""
from collections import Counter
from datetime import datetime
import math

from skill_inputs import read_input

VENUES = ("bybit", "bitget_futures", "huobi_dm")
DATASET = "market.derivatives.tickers"


def number(value):
    if type(value) in (int, float) and math.isfinite(value):
        return value
    return None


def read_page(value, coin, max_age, folder=None):
    doc = read_input(value, folder, DATASET)
    q = doc["params"]
    rows = doc["result"]["tickers"]
    if (not coin or "," in coin or q.get("coin_ids") != coin or q.get("contract_type") != "perpetual"
            or q.get("order") != "open_interest_desc" or q.get("page", 1) != 1):
        raise ValueError("Use the first perpetual OI page for one specified coin")
    size = q.get("per_page", 100)
    if (type(size) is not int or not 1 <= size <= 250 or not isinstance(rows, list) or
            doc.get("full_result_included") is False or
            len(rows) > size or doc.get("row_count", len(rows)) != len(rows) or
            any(item.get(k) for item in (doc, doc["result"]) for k in ("error", "truncated", "partial"))):
        raise ValueError("A complete saved page is required")
    stamp = doc.get("saved_at") or doc.get("queried_at")
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if when.utcoffset() is None:
        raise ValueError("A UTC offset is required")
    at = when.timestamp()
    board, seen, excluded = {}, set(), Counter()
    for i, row in enumerate(rows, 1):
        venue, symbol = row.get("exchange_id"), row.get("symbol")
        if venue not in VENUES:
            excluded["outside_venues"] += 1
            continue
        if (row.get("coin_id") != coin or row.get("rwa_id") or row.get("contract_type") != "perpetual"
                or row.get("expired_at") is not None or not isinstance(symbol, str) or not symbol.strip()):
            excluded["unverified_contract"] += 1
            continue
        key = (venue, symbol)
        if key in seen:
            raise ValueError("Repeated contract key")
        seen.add(key)
        trade = number(row.get("last_traded_at"))
        if trade is None or trade <= 0 or not 0 <= int(at) - trade <= max_age:
            excluded["stale_future_or_undated"] += 1
            continue
        oi = number(row.get("open_interest"))
        if oi is None or oi < 0:
            excluded["unusable_open_interest"] += 1
            continue
        index = number(row.get("index"))
        board[key] = dict(row=i, trade_s=trade, oi=oi, rate=number(row.get("funding_rate")),
                          index=index if index and index > 0 else None, index_id=row.get("index_id"))
    info = dict(result_id=doc["result_id"], version=doc.get("dataset_version"),
                retrieved_at=stamp, retrieved_s=at, rows=len(rows),
                full_page=len(rows) == size, eligible=len(board), excluded=dict(excluded),
                venues_missing=sorted(set(VENUES) - {k[0] for k in board}))
    return board, info, q

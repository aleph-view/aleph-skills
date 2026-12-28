"""Aggregate dated base-side spot tickers into sample venue shares and representative quotes."""
import argparse
import json
import math
from collections import Counter, defaultdict
from datetime import datetime

from skill_inputs import data_directory, read_input

DATASET = "market.coins.tickers"


def timestamp(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if stamp.utcoffset() is not None:
            return stamp.timestamp()
    except (TypeError, ValueError, AttributeError):
        pass


def number(value):
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return value


def rejection(row, coin, as_of):
    if row.get("coin_id") != coin:
        return "quote_side" if row.get("target_coin_id") == coin else "unverified_side"
    if not ((row.get("market") or {}).get("identifier") and row.get("base") and row.get("target")):
        return "missing_market_or_pair"
    if row.get("is_stale") is not False or row.get("is_anomaly") is not False:
        return "quality_flags"
    for field in ("last_fetch_at", "last_traded_at"):
        when = timestamp(row.get(field))
        if when is None or not 0 <= as_of - when <= 3600:
            return "stale_or_undated"
    if not number((row.get("converted_volume") or {}).get("usd")):
        return "missing_or_zero_turnover"


def analyze(docs, coin, cutoff):
    pages = []
    retrieved = []
    accepted = {}
    excluded = Counter()
    raw_rows = 0
    for page, doc in enumerate(docs, 1):
        p = doc["params"]
        if (p.get("id") != coin or p.get("page", 1) != page or p.get("order", "volume_desc") != "volume_desc"
                or p.get("exchange_ids") or p.get("dex_pair_format","contract_address") != "contract_address"):
            raise ValueError("Expected consecutive unfiltered volume-ranked ticker pages for the selected coin")
        stamp = doc.get("saved_at") or doc.get("queried_at")
        when = timestamp(stamp)
        if when is None:
            raise ValueError("Each ticker page needs a dated receipt")
        if cutoff is not None and when > cutoff:
            return dict(coin_id=coin, coverage="snapshot_after_cutoff", cutoff_s=cutoff,
                        page=page, retrieved_at=stamp, receipt=doc["result_id"], venues=[])
        if cutoff is not None and cutoff - when > 3600:
            return dict(coin_id=coin, coverage="no_contemporaneous_snapshot", cutoff_s=cutoff,
                        page=page, retrieved_at=stamp, receipt=doc["result_id"], venues=[])
        retrieved.append(when)
        if max(retrieved) - min(retrieved) > 600:
            raise ValueError("Ticker pages span more than ten minutes. Use one snapshot series")
        rows = doc["result"]["tickers"]
        pages.append(dict(page=page, receipt=doc["result_id"], retrieved_at=stamp, rows=len(rows)))
        raw_rows += len(rows)
        for row in rows:
            reason = rejection(row, coin, when)
            if reason:
                excluded[reason] += 1
                continue
            venue = row["market"]["identifier"]
            pool = row.get("pool_id") or row.get("pool_address")
            key = (venue, row["base"], row["target"], pool)
            quote = dict(venue=venue, base=row["base"], target=row["target"], pool=pool,
                         volume_24h_usd=row["converted_volume"]["usd"],
                         spread_pct=number(row.get("bid_ask_spread_percentage")),
                         depth_up_2pct_usd=number(row.get("cost_to_move_up_usd")),
                         depth_down_2pct_usd=number(row.get("cost_to_move_down_usd")),
                         trust_score=row.get("trust_score"), traded_at=row["last_traded_at"],
                         fetched_at=row["last_fetch_at"], page=page)
            if key in accepted:
                excluded["repeated_or_indistinguishable_pair"] += 1
                if timestamp(quote["fetched_at"]) <= timestamp(accepted[key]["fetched_at"]):
                    continue
            accepted[key] = quote
    groups = defaultdict(list)
    for row in accepted.values():
        groups[row["venue"]].append(row)
    total = sum(r["volume_24h_usd"] for r in accepted.values())
    venues = []
    for venue, rows in groups.items():
        volume = sum(r["volume_24h_usd"] for r in rows)
        venues.append(dict(venue=venue, pairs=len(rows), volume_24h_usd=volume, share_pct=100 * volume / total,
                           representative=max(rows, key=lambda r:r["volume_24h_usd"])))
    venues.sort(key=lambda x:(-x["volume_24h_usd"], x["venue"]))
    return dict(coin_id=coin, pages=pages, pagination="short_final_page" if pages[-1]["rows"] < 100 else "open",
                coverage="eligible_base_pairs" if venues else "no_eligible_pairs",
                received_rows=raw_rows, eligible_pairs=len(accepted), excluded=dict(excluded),
                denominator_usd=total if venues else None, venue_count=len(venues),
                pairs_with_two_sided_depth=sum(r["depth_up_2pct_usd"] is not None and
                                              r["depth_down_2pct_usd"] is not None for r in accepted.values()),
                top_three_share_pct=sum(r["share_pct"] for r in venues[:3]) if venues else None, venues=venues)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--as-of", type=int, help="Latest permissible receipt time in Unix seconds")
    args = parser.parse_args()
    docs = [read_input(args.primary, dataset=DATASET)]
    docs.extend(read_input(ref, data_directory(args.primary), DATASET) for ref in args.page)
    print(json.dumps(analyze(docs, args.coin, args.as_of), allow_nan=False))


if __name__ == "__main__":
    main()

"""Rank network samples by reported volume of native-asset DEX tickers."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import json
import re
import sys

from skill_inputs import read_input


def check(ok, message):
    if not ok:
        raise ValueError(message)


def instant(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Specify a timezone")
    return stamp.astimezone(timezone.utc)


def amount(value):
    check(type(value) in (str, float, int) and re.fullmatch(r"\d{1,50}(?:\.\d{1,40})?", str(value)),
          "Use finite nonnegative USD amounts")
    return Decimal(str(value))


def label(value):
    check(isinstance(value, str) and value.strip() == value and value.isprintable() and value,
          "Invalid identifier")
    return value


def canonical(address):
    check(re.fullmatch(r"0[xX][0-9A-Fa-f]{40}", address), "Expected an EVM contract address")
    return address.lower()


def pct(value, base):
    return format(value * 100 / base, ".8f") if base else None


def receipt(path, dataset, as_of):
    doc = read_input(path, dataset=dataset)
    check(re.fullmatch("[0-9a-f]{32}", doc["result_id"]), "Use a saved result")
    check(instant(doc["saved_at"]) <= instant(as_of), "Receipt saved after the requested cutoff")
    check(not any(section.get(k) for section in (doc, doc["result"])
                  for k in ("partial", "truncated", "error")), "Incomplete receipt")
    return doc


def mappings(items):
    markets, chains = {}, set()
    for chain_id, market, name in items:
        check(re.fullmatch(r"[1-9][0-9]{0,20}", chain_id), "Invalid chain ID")
        check(chain_id not in chains and market not in markets, "Choose one distinct venue per network")
        markets[label(market)] = (chain_id, label(name))
        chains.add(chain_id)
    check(len(chains) >= 2, "Choose two or more verified peer networks")
    return markets


def identify(row, asset):
    base, target = canonical(row["base"]), canonical(row["target"])
    check(base != target, "Repeated pair address")
    base_id, target_id = label(row["coin_id"]), label(row["target_coin_id"])
    check(base_id != target_id and asset in (base_id, target_id), "Conflicting coin IDs")
    side = "base" if base_id == asset else "target"
    own, other = (base, target) if side == "base" else (target, base)
    check(int(own, 16) == 0 and int(other, 16) > 0, "Expected the verified native currency convention")
    return side, other, target_id if side == "base" else base_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--asset", required=True)
    parser.add_argument("--venue", nargs=3, metavar=("CHAIN_ID", "MARKET_ID", "MARKET_NAME"),
                        action="append", required=True)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--trade-age-minutes", type=int, default=1440)
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    venues = mappings(args.venue)
    check(1 <= args.trade_age_minutes <= 1440, "Use a trade age from 1 to 1440 minutes")
    doc = receipt(args.receipt, "market.coins.tickers", args.as_of)
    params = doc["params"]
    check(params["id"] == label(args.asset) and not params.get("exchange_ids")
          and params.get("order", "volume_desc") == "volume_desc"
          and params.get("dex_pair_format", "contract_address") == "contract_address"
          and type(params.get("page", 1)) is int and params.get("page", 1) == args.page > 0,
          "Wrong asset, exchange filter, sorting, page or address format")
    rows = doc["result"]["tickers"]
    check(isinstance(rows, list) and rows and doc.get("row_count", len(rows)) == len(rows),
          "Empty or incomplete page")
    saved = instant(doc["saved_at"])
    age = timedelta(minutes=args.trade_age_minutes)
    groups, excluded, seen, fetches = {}, [], set(), set()
    other = 0
    for i, row in enumerate(rows):
        market = row["market"]
        venue = label(market["identifier"])
        if venue not in venues:
            other += 1
            continue
        chain, expected = venues[venue]
        check(market["name"] == expected, "Market name disagrees with verified venue")
        if row.get("is_stale") is not False or row.get("is_anomaly") is not False:
            excluded.append(dict(index=i, chain_id=chain, reason="stale_anomaly_or_unknown"))
            continue
        if not all(row.get(field) for field in ("last_fetch_at", "last_traded_at", "timestamp")):
            excluded.append(dict(index=i, chain_id=chain, reason="missing_clock"))
            continue
        fetched, traded, stamped = map(instant, (row["last_fetch_at"], row["last_traded_at"], row["timestamp"]))
        check(max(fetched, traded, stamped) <= saved, "Ticker clock later than receipt")
        if saved - fetched > timedelta(minutes=15) or saved - min(stamped, traded) > age:
            excluded.append(dict(index=i, chain_id=chain, reason="outside_age_limit"))
            continue
        side, contract, counter = identify(row, args.asset)
        check((chain, contract) not in seen, "Ambiguous duplicate pair including reverse order")
        seen.add((chain, contract))
        usd = amount(row["converted_volume"]["usd"])
        fetches.add(fetched)
        groups.setdefault(venue, []).append(dict(index=i, native_side=side, counter_id=counter,
                                                 counter_address=contract, reported_usd=str(usd),
                                                 last_traded_at=row["last_traded_at"], timestamp=row["timestamp"],
                                                 traded_after_fetch=traded > fetched))
    check(len(groups) >= 2, "Need eligible markets from two different networks")
    check(len(fetches) == 1, "Compare only markets with a common fetch timestamp")
    sums = {market: sum(Decimal(p["reported_usd"]) for p in pairs) for market, pairs in groups.items()}
    total = sum(sums.values())
    check(total > 0, "No reported sample volume")
    board = []
    for market in sorted(groups, key=lambda k: (-sums[k], k)):
        chain, name = venues[market]
        pairs = groups[market]
        peak = max(Decimal(p["reported_usd"]) for p in pairs)
        board.append(dict(chain_id=chain, market_id=market, market_name=name,
                          rank=1+sum(v > sums[market] for v in sums.values()),
                          reported_usd=str(sums[market]), share_pct=pct(sums[market], total),
                          largest_pair_share_pct=pct(peak, sums[market]), pair_count=len(pairs), pairs=pairs))
    return dict(status="matched_venue_samples", receipt=doc["result_id"], saved_at=doc["saved_at"],
                as_of=args.as_of, asset_id=args.asset, page=args.page, page_tickers=len(rows),
                common_fetch_at=next(iter(fetches)).isoformat(), max_trade_age_minutes=args.trade_age_minutes,
                sample_reported_usd=str(total), ranking=board, other_venue_tickers=other, excluded=excluded,
                unmatched_chain_ids=[v[0] for k, v in venues.items() if k not in groups])


if __name__ == "__main__":
    try:
        with localcontext() as context:
            context.prec = 100
            print(json.dumps(main(), allow_nan=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ArithmeticError, RecursionError) as error:
        reason = str(error) if type(error) is ValueError else "Missing or malformed evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

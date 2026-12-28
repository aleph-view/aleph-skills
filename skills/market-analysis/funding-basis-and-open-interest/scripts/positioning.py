"""Analyze a dated sample of perpetuals or dated futures and compare matched contracts."""
import argparse
import json
import math
from collections import Counter
from datetime import datetime

from skill_inputs import data_directory, read_input

TICKERS = "market.derivatives.tickers"
UNDERLYINGS = "market.derivatives.underlying_markets"


def number(value):
    if isinstance(value, bool):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def received(doc):
    value = doc.get("saved_at") or doc.get("queried_at")
    if not value:
        raise ValueError("Each snapshot requires a retrieval timestamp")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Each receipt time needs a UTC offset")
    return dt.timestamp()


def sample(docs, coin, kind, cutoff):
    rows = {}
    exclusions = Counter()
    pages = []
    times = [received(d) for d in docs]
    info = dict(pages=pages, earliest_receipt_s=min(times), latest_receipt_s=max(times))
    if max(times) - min(times) > 600:
        raise ValueError("Ticker pages must belong to one ten-minute collection interval")
    first_params = docs[0]["params"]
    scope = {k: v for k, v in first_params.items() if k != "page"}
    for page, (doc, when) in enumerate(zip(docs, times), 1):
        p = doc["params"]
        if (p.get("coin_ids") != coin or p.get("contract_type") != kind or p.get("page", 1) != page
                or {k:v for k,v in p.items() if k != "page"} != scope):
            raise ValueError("Expected consecutive like-for-like pages for the specified coin and contract type")
        raw = doc["result"]["tickers"]
        pages.append(dict(page=page, receipt=doc["result_id"], rows=len(raw), retrieved_s=when))
        for row in raw:
            exchange, symbol = row.get("exchange_id"), row.get("symbol")
            expiry = number(row.get("expired_at")) if kind == "futures" else None
            last = number(row.get("last_traded_at"))
            if row.get("coin_id") != coin or row.get("contract_type") != kind:
                reason = "other_or_unverified_contract"
            elif not exchange or not symbol:
                reason = "missing_contract_key"
            elif last is None or not 0 <= when-last <= 3600:
                reason = "stale_or_undated"
            elif kind == "futures" and (not expiry or expiry <= when):
                reason = "expired_or_unknown_maturity"
            else:
                reason = None
            if reason:
                exclusions[reason] += 1
                continue
            key = exchange, symbol, expiry
            if key in rows:
                exclusions["duplicate"] += 1
                if rows[key]["last_traded_at"] >= last:
                    continue
            item = {k:number(row.get(k)) for k in ("price", "index", "basis", "open_interest", "volume_24h")}
            for name in ("open_interest", "volume_24h"):
                if item[name] is not None and item[name] < 0:
                    item[name] = None
            item.update(exchange=exchange, symbol=symbol, expires_s=expiry, last_traded_at=last,
                        funding_rate=number(row.get("funding_rate")) if kind == "perpetual" else None,
                        page=page)
            rows[key] = item
    info.update(pagination="short_page" if pages[-1]["rows"] < scope.get("per_page", 100) else "open",
                exclusions=dict(exclusions))
    if cutoff is not None and (max(times) > cutoff or cutoff-min(times) > 3600):
        info["coverage"] = "no_contemporaneous_snapshot"
        return info, {}
    info["coverage"] = "sampled" if rows else "no_eligible_contracts"
    return info, rows


def pct(current, prior):
    if current is not None and prior is not None and prior > 0:
        return 100 * (current / prior - 1)


def comparisons(current, previous, linear):
    matched = []
    for key in sorted(current.keys() & previous.keys()):
        row, old = current[key], previous[key]
        oi, prior = row["open_interest"], old["open_interest"]
        change = pct(oi, prior)
        if row["last_traded_at"] <= old["last_traded_at"]:
            continue
        index, old_index = row["index"], old["index"]
        quantity = None
        difference = oi - prior if oi is not None and prior is not None else None
        if (difference is not None and key[:2] in linear and index is not None and index > 0
                and old_index is not None and old_index > 0):
            quantity = pct(oi/index, prior/old_index)
        matched.append(dict(exchange=key[0], symbol=key[1], expires_s=key[2],
                            from_trade_s=old["last_traded_at"], to_trade_s=row["last_traded_at"],
                            previous_oi=prior, current_oi=oi, oi_change=difference, oi_change_pct=change,
                            previous_funding=old["funding_rate"], current_funding=row["funding_rate"],
                            index_return_pct=pct(index, old_index), linear_quantity_proxy_change_pct=quantity))
    differences = [r["oi_change"] for r in matched if r["oi_change"] is not None]
    return dict(overlapping_keys=len(current.keys() & previous.keys()), comparable_contracts=len(differences),
                increased=sum(v > 0 for v in differences), decreased=sum(v < 0 for v in differences), contracts=matched)


def maturity_spread(contracts, exchange, near_symbol, far_symbol):
    """The caller confirms product specifications before supplying comparable legs."""
    result = dict(exchange=exchange, near_symbol=near_symbol, far_symbol=far_symbol)
    legs = []
    for symbol in (near_symbol, far_symbol):
        found = [r for r in contracts if r["exchange"] == exchange and r["symbol"] == symbol]
        if len(found) != 1:
            return dict(result, coverage="missing_or_ambiguous_leg")
        legs.append(found[0])
    near, far = legs
    if near["expires_s"] >= far["expires_s"]:
        raise ValueError("The first futures leg must mature before the second")
    if abs(near["last_traded_at"]-far["last_traded_at"]) > 300:
        return dict(result, coverage="unaligned_trades")
    if any((r["price"] or 0) <= 0 or (r["index"] or 0) <= 0 for r in legs):
        return dict(result, coverage="missing_price_or_index")
    short, long = [pct(r["price"], r["index"]) for r in legs]
    return dict(result, coverage="comparable_legs", near_expires_s=near["expires_s"], far_expires_s=far["expires_s"],
                near_premium_pct=short, far_premium_pct=long, far_minus_near_pp=long-short)


def underlying_snapshot(doc, coin, cutoff, ticker_snapshot=None):
    if doc["params"].get("coin_ids") != coin:
        raise ValueError("Underlying receipt must select the same coin")
    t = received(doc)
    result = dict(retrieved_s=t, receipt=doc["result_id"], ticker_alignment="standalone")
    if cutoff is not None and not 0 <= cutoff-t <= 3600:
        return dict(result, coverage="no_contemporaneous_snapshot")
    if ticker_snapshot:
        aligned = (ticker_snapshot["coverage"] == "sampled" and
                   abs(t-ticker_snapshot["latest_receipt_s"]) <= 600)
        result["ticker_alignment"] = "aligned" if aligned else "separate_observation"
    matches = [r for r in doc["result"]["underlyings"] if r.get("id") == coin and r.get("underlying_type") == "coin"]
    if len(matches) != 1:
        return dict(result, coverage="unavailable")
    fields = ("open_interest", "open_interest_change_percentage_1h", "open_interest_change_percentage_24h",
              "funding_rate", "total_volume", "price_change_percentage_24h")
    return dict(result, coverage="provider_aggregate", **{k:number(matches[0].get(k)) for k in fields})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--type", choices=("perpetual", "futures"), default="perpetual")
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--prior-page", action="append", default=[])
    parser.add_argument("--underlying")
    parser.add_argument("--linear-usd-oi", nargs=2, action="append", default=[], metavar=("EXCHANGE", "SYMBOL"))
    parser.add_argument("--curve", nargs=3, action="append", default=[], metavar=("EXCHANGE", "NEAR", "FAR"))
    parser.add_argument("--as-of", type=int)
    args = parser.parse_args()
    if args.curve and args.type != "futures":
        parser.error("--curve requires dated futures")
    directory = data_directory(args.primary)
    primary = read_input(args.primary)
    if primary.get("dataset_id") == UNDERLYINGS:
        if args.page or args.prior_page or args.underlying or args.linear_usd_oi or args.curve:
            parser.error("Use only the coin and optional cutoff with a standalone underlying receipt")
        agg = underlying_snapshot(primary, args.coin, args.as_of)
        print(json.dumps(dict(coin_id=args.coin, contract_type="aggregate", underlying=agg, comparison=None)))
        return
    if primary.get("dataset_id") != TICKERS:
        parser.error("Expected a derivatives ticker or underlying receipt")
    docs = [primary]
    docs.extend(read_input(p, directory, TICKERS) for p in args.page)
    coverage, rows = sample(docs, args.coin, args.type, args.as_of)
    contracts = sorted(rows.values(), key=lambda r:(r["exchange"], r["expires_s"] or 0, r["symbol"]))
    result = dict(coin_id=args.coin, contract_type=args.type, snapshot=coverage, eligible_contracts=len(rows),
                  venues=len({k[0] for k in rows}), contracts=contracts,
                  contracts_with_oi=sum(r["open_interest"] is not None for r in contracts),
                  comparison=None, underlying=None)
    if args.type == "perpetual":
        rates = [r["funding_rate"] for r in contracts if r["funding_rate"] is not None]
        result["funding_signs"] = dict(positive=sum(v > 0 for v in rates), negative=sum(v < 0 for v in rates),
                                      zero=rates.count(0), missing=len(rows)-len(rates))
    if args.curve:
        result["maturity_spreads"] = [maturity_spread(contracts, *legs) for legs in args.curve]
    if args.prior_page and coverage["coverage"] == "sampled":
        old_docs = [read_input(p, directory, TICKERS) for p in args.prior_page]
        old_info, old_rows = sample(old_docs, args.coin, args.type, None)
        if old_info["latest_receipt_s"] >= coverage["earliest_receipt_s"]:
            raise ValueError("Prior receipts must precede the current sample")
        result["comparison"] = dict(prior=old_info, **comparisons(rows, old_rows, set(map(tuple, args.linear_usd_oi))))
    if args.underlying:
        doc = read_input(args.underlying, directory, UNDERLYINGS)
        result["underlying"] = underlying_snapshot(doc, args.coin, args.as_of, coverage)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()

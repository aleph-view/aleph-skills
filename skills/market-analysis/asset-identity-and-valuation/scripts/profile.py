"""Resolve an asset’s identity, retain a discovery observation and summarize a dated valuation."""
import argparse
import json
import math
import re
from datetime import datetime

from skill_inputs import data_directory, read_input

SEARCH = "market.search_id_map.search"
DETAILS = "market.coins.details"
CONTRACT = "market.coins.details_by_contract"


def ratio(a, b):
    if all(type(x) in (float, int) and math.isfinite(x) and x >= 0 for x in (a, b)) and b > 0:
        return 100 * a / b


def contracts_match(a, b):
    if not a or not b:
        return False
    if re.fullmatch(r"0x[0-9a-fA-F]{40}", a):
        return a.lower() == b.lower()
    return a == b


def search(doc):
    query = doc["params"]["query"].strip().casefold()
    choices = {r["id"]: {k: r.get(k) for k in ("id", "name", "symbol", "market_cap_rank")}
               for r in doc["result"]["coins"] if r.get("id")}
    hits = [r for r in choices.values() if query in
            {(r.get(k) or "").casefold() for k in ("name", "symbol", "id")}]
    return dict(status="resolved" if len(hits) == 1 else "needs_identity",
                coin_id=hits[0]["id"] if len(hits) == 1 else None,
                candidates=hits or list(choices.values())[:8], receipt=doc["result_id"])


def discovery(doc, coin):
    if doc.get("source") != "run_python" or doc.get("exit_code") != 0:
        raise ValueError("Expected a successful saved asset screening report")
    screen = json.loads(doc["result"]["stdout"])
    if screen.get("format") == "trending-asset-screening/v2":
        if screen["status"] not in ("ranked", "baseline", "compared", "duplicate", "unchanged", "incomplete"):
            raise ValueError("This observation cannot establish a discovery selection")
        for row in screen["board"]:
            if row["coin_id"] == coin:
                return dict(report_receipt=doc["result_id"], board_receipt=screen["board_receipt"],
                            observed_at=screen["observed_at"], shortlisted=coin in screen["candidates"],
                            selection_basis="search_rank", dataset_id=screen["dataset_id"],
                            series_id=screen["series_id"], result_limit=screen["result_limit"], row=row)
        raise ValueError("The selected coin is absent from this discovery report")
    if screen.get("format") not in ("trending-asset-screening/v1", "coingecko-trending-screening/v1"):
        raise ValueError("Unexpected discovery report format")
    for row in screen["board"]:
        if row["coin_id"] == coin:
            return dict(report_receipt=doc["result_id"], board_receipt=screen["board_receipt"],
                        observed_at=screen["observed_at"], shortlisted=coin in screen["candidates"],
                        direction=screen.get("direction", "both"), result_limit=screen.get("result_limit", 3), row=row)
    raise ValueError("The selected coin is absent from this discovery report")


def profile(doc, markets=None, as_of=None):
    ds = doc["dataset_id"]
    if ds not in (DETAILS, CONTRACT):
        raise ValueError("Expected asset details by ID or by platform and contract")
    p = doc["params"]
    rows = doc["result"]["coins"]
    rows = [r for r in rows if r.get("id") and (
        contracts_match((r.get("platforms") or {}).get(p["id"]), p["contract_address"])
        if ds == CONTRACT else r["id"] == p["id"])]
    if len(rows) != 1:
        return dict(status="needs_identity", coin_id=None, receipt=doc["result_id"])
    row = rows[0]
    result = dict(status="verified", coin_id=row["id"], name=row.get("name"), symbol=row.get("symbol"),
                  categories=row.get("categories") or [], platforms={k:v for k,v in (row.get("platforms") or {}).items() if k and v},
                  primary_platform=row.get("asset_platform_id"), homepages=(row.get("links") or {}).get("homepage", []),
                  public_notice=row.get("public_notice"), has_supply_breakdown=row.get("has_supply_breakdown"),
                  observed_at=doc.get("saved_at") or doc.get("queried_at"), receipt=doc["result_id"], valuation=None)
    if markets is not None:
        if markets["params"].get("vs_currency") != "usd" or row["id"] not in (markets["params"].get("ids") or "").split(","):
            raise ValueError("Query USD markets by the verified coin ID")
        quotes = [q for q in markets["result"]["coins"] if q["id"] == row["id"]]
        if len(quotes) == 1:
            q = quotes[0]
            retrieved = markets.get("saved_at") or markets.get("queried_at")
            if as_of is not None:
                observed = q.get("last_updated") or retrieved
                status = "unknown_observation_time"
                if isinstance(observed, str):
                    try:
                        stamp = datetime.fromisoformat(observed.replace("Z", "+00:00"))
                        if stamp.utcoffset() is not None:
                            status = "dated_snapshot" if stamp.timestamp() <= as_of else "snapshot_after_cutoff"
                    except ValueError:
                        pass
                result["valuation_evidence"] = dict(status=status, cutoff_s=as_of, observed_at=observed,
                                                    retrieved_at=retrieved, receipt=markets["result_id"])
                if status != "dated_snapshot":
                    return result
            fields = ("current_price", "market_cap", "market_cap_rank", "fully_diluted_valuation",
                      "circulating_supply", "total_supply", "max_supply")
            result["valuation"] = {**{k:q.get(k) for k in fields}, "currency":"usd",
                                   "circulating_of_total_pct":ratio(q.get("circulating_supply"), q.get("total_supply")),
                                   "cap_of_fdv_pct":ratio(q.get("market_cap"), q.get("fully_diluted_valuation")),
                                   "provider_updated_at":q.get("last_updated"),
                                   "retrieved_at":retrieved,
                                   "receipt":markets["result_id"]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--markets")
    parser.add_argument("--discovery")
    parser.add_argument("--as-of", type=int, help="Latest UTC Unix second for valuation observations")
    args = parser.parse_args()
    doc = read_input(args.primary)
    directory = data_directory(args.primary)
    if doc.get("dataset_id") == SEARCH:
        result = search(doc)
    else:
        markets = read_input(args.markets, directory, "market.coins.markets") if args.markets else None
        result = profile(doc, markets, args.as_of)
        if args.discovery and result["coin_id"]:
            try:
                saved = read_input(args.discovery, directory)
            except FileNotFoundError:
                result["discovery"] = dict(status="report_unavailable", report_receipt=args.discovery)
            else:
                result["discovery"] = discovery(saved, result["coin_id"])
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()

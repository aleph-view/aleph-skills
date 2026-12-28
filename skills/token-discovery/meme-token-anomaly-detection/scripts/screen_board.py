"""Screen meme token observations using the same admission rules as the DEX pool screen."""
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from anomaly_rules import MINUTES, acceleration, cap_move, number, rank_cohort, turnover


DATASET = "onchain:new_trending_pools:meme_trending"
WINDOWS = {"5m": "m5", "1h": "h1", "6h": "h6", "24h": "h24"}
CHAINS = {"solana", "bsc", "base", "ethereum", "arbitrum", "hyperevm", "robinhood", "arc", "stable", "avalanche", "elysium"}
BASELINES = {"5m": "30m", "1h": "6h", "6h": "24h"}
METHODS = {"turnover": turnover, "acceleration": acceleration, "cap_move": cap_move}


def utc(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo else None


def minutes_since(later, earlier):
    if later is None or earlier is None:
        return None
    return Decimal((later - earlier) // timedelta(microseconds=1)) / 60_000_000


def series(row, field, selected):
    nested = row.get(field + "_by_window") or {}
    if not isinstance(nested, dict):
        raise ValueError(f"{field}_by_window must be a mapping.")
    fields = {**WINDOWS, "30m": "m30"}
    values = {fields.get(key, key): value for key, value in nested.items() if key in fields or key in MINUTES}
    if row.get(field) is not None and selected in fields:
        values[fields[selected]] = row[field]
    if field == "price_change_pct" and row.get("price_change_5m_pct") is not None:
        values.setdefault("m5", row["price_change_5m_pct"])
    elif field == "volume_usd" and row.get("volume_5m_usd") is not None:
        values.setdefault("m5", row["volume_5m_usd"])
    return values


def observations(doc, limit=100):
    if not isinstance(doc, dict) or doc.get("dataset_id") not in (DATASET, "data:" + DATASET):
        raise ValueError("Supply a Meme Trending Board receipt.")
    params, result = doc.get("params"), doc.get("result")
    if not isinstance(params, dict) or not isinstance(result, dict) or not isinstance(result.get("tokens"), list):
        raise ValueError("The board requires params and result.tokens.")
    chain, interval = params.get("chain", "solana"), params.get("interval", "5m")
    if not isinstance(chain, str) or chain not in CHAINS or interval not in ("1m", *WINDOWS):
        raise ValueError("Choose a supported meme token board chain and ranking interval.")
    rows = result["tokens"][:limit]
    if any(not isinstance(row, dict) or (row.get("chain"), row.get("interval")) != (chain, interval) for row in rows):
        raise ValueError("Token rows must match the chain and interval of the board.")
    times = {utc(row["observed_at"]) for row in rows if row.get("observed_at")}
    if len(times) > 1 or None in times:
        raise ValueError("Token observations must share one valid UTC cutoff.")
    stamp = next(iter(times)) if times else utc(doc.get("observed_at") or doc.get("queried_at") or doc.get("saved_at"))
    identities, conflicts, omitted = {}, set(), []
    pattern = r"[1-9A-HJ-NP-Za-km-z]{32,44}" if chain == "solana" else r"0x[0-9A-Fa-f]{40}"
    for i, row in enumerate(rows, 1):
        address = row.get("token_address")
        rank = row.get("rank")
        if not isinstance(address, str) or not re.fullmatch(pattern, address) or type(rank) != int or rank < 1:
            omitted.append({"position": i, "reason": "invalid_identity_or_rank"})
            continue
        key = address if chain == "solana" else address.lower()
        if key in identities:
            first = identities[key]
            if any(row.get(k) != first.get(k) for k in row.keys() | first.keys() if k not in ("rank", "token_address")):
                conflicts.add(key)
            omitted.append({"position": rank, "reason": "duplicate"})
        else:
            identities[key] = row
    for key in sorted(conflicts):
        omitted.append({"position": identities.pop(key)["rank"], "reason": "conflicting_duplicate"})
    return chain, interval, stamp, identities, omitted


def comparison(doc, chain, interval, cutoff, *, previous_day=False):
    if doc is None:
        return {}, {"status": "not_supplied"}
    try:
        other_chain, other_window, stamp, rows, _ = observations(doc)
    except ValueError as exc:
        return {}, {"status": "invalid_comparison", "reason": str(exc)}
    detail = {"receipt": doc.get("result_id"), "observed_at": stamp.isoformat() if stamp else None}
    if (other_chain, other_window) != (chain, interval):
        return {}, {**detail, "status": "different_chain_or_interval"}
    if stamp is None or cutoff is None:
        return {}, {**detail, "status": "missing_time"}
    target = cutoff - timedelta(days=1) if previous_day else cutoff
    tolerance = timedelta(minutes=15 if previous_day else 1)
    if abs(target - stamp) > tolerance:
        return {}, {**detail, "status": "outside_time_tolerance"}
    return rows, {**detail, "status": "matched"}


def screen(doc, *, window=None, limit=20, enclosing=None, prior=None):
    if type(limit) != int or not 1 <= limit <= 100:
        raise ValueError("Use a limit between 1 and 100.")
    chain, interval, cutoff, tokens, omitted = observations(doc, limit)
    requested = window or interval
    if requested not in WINDOWS:
        raise ValueError("Use a measured window of 5m, 1h, 6h or 24h.")
    enclosing_window = BASELINES.get(requested)
    longer, longer_status = comparison(enclosing, chain, enclosing_window, cutoff)
    previous, previous_status = comparison(prior, chain, "24h", cutoff, previous_day=True)
    eligible_windows = [name for name, field in WINDOWS.items() if MINUTES[field] <= MINUTES[WINDOWS[requested]]]
    measured, prepared = {}, {}
    for key, token in tokens.items():
        age = minutes_since(cutoff, utc(token.get("created_at")))
        volumes = series(token, "volume_usd", interval)
        prices = series(token, "price_change_pct", interval)
        if key in longer and enclosing_window in WINDOWS:
            field = WINDOWS[enclosing_window]
            if number(volumes.get(field)) is None:
                volumes[field] = longer[key].get("volume_usd")
        prior_day = None
        if key in previous:
            old = previous[key]
            old_age = minutes_since(utc(previous_status["observed_at"]), utc(old.get("created_at")))
            old_volume = number(old.get("volume_usd"))
            if old_age is not None and old_age >= 1440 and old_volume is not None:
                prior_day = {"volume": old_volume, "prior_at": previous_status["observed_at"],
                             "prior_source": previous_status["receipt"]}
        complete = [w for w in eligible_windows if age is not None and age >= MINUTES[WINDOWS[w]]]
        measured[key] = next((w for w in reversed(complete) if w == requested or
                              number(volumes.get(WINDOWS[w])) is not None or
                              number(prices.get(WINDOWS[w]), -100) is not None), None)
        cap = number(token.get("market_cap_usd"))
        prepared[key] = {"volumes": volumes, "prices": prices, "age_minutes": age, "valuation": cap if cap else None,
                         "valuation_source": "market_cap_usd", "prior_day": prior_day}
    matches = []
    coverage = {name: Counter() for name in METHODS}
    for w in eligible_windows:
        if w not in measured.values():
            continue
        field = WINDOWS[w]
        keys = [key for key, r in prepared.items() if r["age_minutes"] is not None and r["age_minutes"] >= MINUTES[field]]
        cohort = []
        for key in keys:
            row = prepared[key]
            volume = number(row["volumes"].get(field))
            ratio = volume / row["valuation"] if volume is not None and row["valuation"] else None
            cohort.append({**row, "volume": volume, "ratio": ratio, "field": field, "window": w,
                           "change": number(row["prices"].get(field), -100)})
        rank_cohort(keys, cohort)
        for key, row in zip(keys, cohort):
            if measured[key] != w:
                continue
            hits = {}
            for name, evaluate in METHODS.items():
                status, values = evaluate(row)
                coverage[name][status] += 1
                if values is not None:
                    hits[name] = values
            if hits:
                token = tokens[key]
                matches.append({"position": token["rank"], "chain": chain, "token_address": token["token_address"],
                                "symbol": token.get("symbol"), "window": w, "hits": hits})
    gaps = sum(w is None for w in measured.values())
    if gaps:
        for counts in coverage.values():
            counts["no_complete_window"] = gaps
    return {"ok": True, "dataset_id": DATASET, "receipt": doc.get("result_id"), "chain": chain,
            "ranking_period": interval, "requested_window": requested,
            "observed_at": cutoff.isoformat() if cutoff else None,
            "requested_positions": limit, "returned_positions": min(limit, len(doc["result"]["tokens"])),
            "distinct_count": len(tokens), "omitted_rows": omitted,
            "measurement_windows": dict(Counter(w or "unavailable" for w in measured.values())),
            "enclosing_board": longer_status, "prior_board": previous_status, "coverage": coverage,
            "matches": sorted(matches, key=lambda r: r["position"])}


def load(argument, directory):
    if argument is None:
        return None
    if argument.lstrip().startswith("{"):
        return json.loads(argument)
    if re.fullmatch(r"[0-9a-f]{32}", argument):
        return json.loads((directory / (argument + ".json")).read_text())
    return json.loads(Path(argument).read_text())


def load_companion(argument, directory):
    try:
        return load(argument, directory)
    except (ValueError, OSError):
        return {}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Current meme token board receipt as a file or inline JSON")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--window", choices=WINDOWS)
    parser.add_argument("--enclosing", help="A contemporaneous same-chain enclosing-interval receipt")
    parser.add_argument("--prior", help="A same-chain 24h receipt from one day earlier")
    args = parser.parse_args()
    directory = Path("/data") if Path("/data").is_dir() else Path(".")
    if not args.board.lstrip().startswith("{") and Path(args.board).parent != Path("."):
        directory = Path(args.board).parent
    try:
        result = screen(load(args.board, directory), window=args.window, limit=args.limit,
                        enclosing=load_companion(args.enclosing, directory), prior=load_companion(args.prior, directory))
    except (ValueError, OSError) as exc:
        result = {"ok": False, "errors": [{"code": "invalid_meme_board", "message": str(exc)}]}
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()

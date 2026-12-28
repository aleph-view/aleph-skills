"""Compare a tokenized product with a fixed set of identified USD peers."""
import argparse
from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path


class EvidenceError(ValueError):
    pass


def check(condition, reason):
    if not condition:
        raise EvidenceError(reason)


def amount(value, signed=False):
    if value is None:
        return None
    check(type(value) in (int, Decimal), "Expected a numeric measure")
    n = Decimal(value)
    check(n.is_finite() and (signed or n >= 0), "Invalid amount")
    return n


def percent(top, base):
    return 100 * top / base if top is not None and base and base > 0 else None


def instant(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    check(t.utcoffset() is not None, "Missing time zone")
    return t


def load(arg):
    inline = arg.startswith("{")
    raw = arg if inline else Path(arg).read_bytes()
    doc = json.loads(raw, parse_float=Decimal)
    check(doc["result_id"] == (None if inline else Path(arg).stem), "Receipt mismatch")
    check(doc["dataset_id"].removeprefix("data:") == "market.coins.markets", "Expected a product market page")
    return doc


def collect(doc, args):
    q, result = doc["params"], doc["result"]
    selection = [args.product, *args.peer]
    check(len(set(selection)) == len(selection) and all(k.strip() and "," not in k for k in selection),
          "Use distinct product IDs")
    check(args.age_s > 0 and args.skew_s >= 0, "Invalid age or alignment limit")
    check(q.get("vs_currency") == "usd", "Use USD observations")
    check(not any(obj.get(k) for obj in (doc, result) for k in ("error", "partial", "truncated")) and
          doc.get("full_result_included") is not False, "Use the entire saved result")
    rows, size = result["coins"], q.get("per_page", 100)
    check(isinstance(rows, list) and type(size) is int and 1 <= size <= 250 and
          len(rows) <= size and len(rows) == doc.get("row_count", len(rows)), "Inconsistent page size")
    saved = doc.get("saved_at") or doc.get("queried_at")
    when = instant(saved)
    seen, board, excluded = set(), {}, {}
    for pos, row in enumerate(rows, 1):
        key = row.get("id")
        if key not in selection:
            continue
        check(key not in seen, "Duplicate product ID")
        seen.add(key)
        if row.get("market_cap") is None:
            excluded[key] = "missing_cap"
            continue
        if not row.get("last_updated"):
            excluded[key] = "undated"
            continue
        age = (when - instant(row["last_updated"])).total_seconds()
        if not 0 <= age <= args.age_s:
            excluded[key] = "stale_or_future"
            continue
        cap = amount(row["market_cap"])
        vol = amount(row.get("total_volume"))
        change = amount(row.get("market_cap_change_24h"), signed=True)
        prior = cap - change if change is not None and cap >= change else None
        board[key] = dict(id=key, name=row["name"], symbol=row.get("symbol"), row=pos,
                          updated_at=row["last_updated"], cap_usd=cap, volume_usd=vol,
                          volume_to_cap_pct=percent(vol, cap), price_usd=amount(row.get("current_price")),
                          price_change_pct_24h=amount(row.get("price_change_percentage_24h"), signed=True),
                          cap_change_usd_24h=change, implied_prior_cap_usd=prior,
                          cap_change_pct_24h=percent(change, prior))
    excluded.update({k: "not_returned" for k in selection if k not in seen})
    check(args.product in board, "Missing, undated or stale primary product")
    anchor = instant(board[args.product]["updated_at"])
    for key in list(board):
        if abs((instant(board[key]["updated_at"]) - anchor).total_seconds()) > args.skew_s:
            excluded[key] = "unaligned"
            del board[key]
    audit = dict(result_id=doc["result_id"], retrieved_at=saved, max_age_s=args.age_s, max_skew_s=args.skew_s,
                 rows=len(rows), page=q.get("page", 1), full_page=len(rows) == size, selection=selection,
                 excluded=excluded, complete_selection=not excluded)
    return audit, sorted(board.values(), key=lambda r: (-r["cap_usd"], r["id"]))


def analyze(doc, args):
    audit, rows = collect(doc, args)
    total = sum(r["cap_usd"] for r in rows)
    for row in rows:
        row["share_pct"] = percent(row["cap_usd"], total)
    paired = [r for r in rows if r["volume_usd"] is not None and r["cap_usd"] > 0]
    cap = sum(r["cap_usd"] for r in paired) if paired else None
    volume = sum(r["volume_usd"] for r in paired) if paired else None
    comparable = [r for r in rows if r["implied_prior_cap_usd"] is not None]
    current = sum(r["cap_usd"] for r in comparable) if comparable else None
    earlier = sum(r["implied_prior_cap_usd"] for r in comparable) if comparable else None
    delta = current - earlier if comparable else None
    return dict(audit=audit, product=args.product, eligible=len(rows), observed_cap_usd=total,
                top_three_share_pct=percent(sum(r["cap_usd"] for r in rows[:3]), total) if len(rows) > 3 else None,
                hhi_10000=sum(r["share_pct"] ** 2 for r in rows) if total and len(rows) > 1 else None,
                paired_activity=dict(assets=len(paired), cap_usd=cap, volume_usd=volume,
                                     coverage_pct=percent(cap, total), volume_to_cap_pct=percent(volume, cap)),
                change_24h=dict(assets=len(comparable), current_usd=current, implied_prior_usd=earlier,
                                delta_usd=delta, change_pct=percent(delta, earlier)),
                assets=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--product", required=True)
    parser.add_argument("--peer", action="append", default=[])
    parser.add_argument("--age-s", type=int, default=3600)
    parser.add_argument("--skew-s", type=int, default=300)
    args = parser.parse_args()
    try:
        output = analyze(load(args.receipt), args)
        print(json.dumps(output, allow_nan=False, default=str))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, ArithmeticError) as error:
        reason = str(error) if isinstance(error, EvidenceError) else "Check object, coverage, fields and dates."
        print(json.dumps({"status": "insufficient_evidence", "reason": reason}))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()

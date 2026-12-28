"""Compare the latest adjacent reported corporate treasury balances for one coin."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
from urllib.parse import urlsplit


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def timestamp(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "Time zone required")
    return stamp


def amount(value, signed=False):
    if value is None:
        return None
    require(type(value) in (int, Decimal), "Expected a numeric amount")
    n = Decimal(value)
    require(n.is_finite() and (signed or n >= 0), "Invalid amount")
    return n


def document(value):
    inline = value.startswith("{")
    raw = value if inline else Path(value).read_bytes()
    doc = json.loads(raw, parse_float=Decimal)
    expected = None if inline else Path(value).stem
    require(doc["result_id"] == expected, "Mismatched receipt ID")
    require(doc["dataset_id"].removeprefix("data:") == "market.public_treasury.transactions",
            "Expected a treasury transaction page")
    result = doc["result"]
    require(doc.get("full_result_included") is not False and
            not any(part.get(k) for part in (doc, result) for k in ("error", "partial", "truncated")),
            "Use the full saved page")
    return doc


def analyze(args):
    doc = document(args.receipt)
    q, rows = doc["params"], doc["result"]["transactions"]
    require(args.entity and args.coin and "," not in args.coin and args.pairs >= 1,
            "Supply one entity, one coin and a positive comparison count")
    require(q.get("entity_id") == args.entity and q.get("coin_ids") == args.coin and
            q.get("page", 1) == 1 and q.get("order", "date_desc") == "date_desc",
            "Use the latest transaction page for the exact entity and coin")
    size = q.get("per_page", 100)
    require(isinstance(rows, list) and type(size) is int and 1 <= size <= 250 and len(rows) <= size and
            len(rows) == doc.get("row_count", len(rows)), "Inconsistent page size")
    stamp = doc.get("saved_at") or doc.get("queried_at")
    cutoff = timestamp(stamp).timestamp()
    ordered = []
    seen = set()
    for pos, r in enumerate(rows, 1):
        require(r["coin_id"] == args.coin, "Different treasury asset")
        dt = amount(r.get("date"))
        require(dt is not None and dt == int(dt), "Ambiguous event time")
        millis = int(dt) if dt >= 10**12 else int(dt) * 1000
        require(1230768000000 <= millis <= cutoff * 1000, "Invalid or future transaction time")
        require(not ordered or millis <= ordered[-1]["event_ms"], "Unexpected time order")
        raw = json.dumps(r, sort_keys=True, default=str)
        if raw in seen:
            continue
        seen.add(raw)
        link = r.get("source_url")
        if link:
            url = urlsplit(link)
            require(url.scheme == "https" and url.hostname and not url.username and not url.password,
                    "Unexpected document link")
        ordered.append(dict(row=pos, event_ms=millis, event_utc=datetime.fromtimestamp(
            millis / 1000, timezone.utc).isoformat(), source_url=link or None, transaction_type=r.get("type"),
            balance=amount(r.get("holding_balance")), reported_change=amount(r.get("holding_net_change"), True),
            transaction_value_usd=amount(r.get("transaction_value_usd"), True)))
    report = dict(result_id=doc["result_id"], entity_id=args.entity, coin_id=args.coin, retrieved_at=stamp,
                  returned=len(rows), duplicate_rows=len(rows)-len(ordered), full_page=len(rows) == size,
                  requested_pairs=args.pairs, observations=ordered[:args.pairs+1], comparisons=[])
    for index in range(min(len(ordered)-1, args.pairs)):
        current, prior = ordered[index:index+2]
        if (current["event_ms"] == prior["event_ms"] or
                index+2 < len(ordered) and prior["event_ms"] == ordered[index+2]["event_ms"]):
            raise ValueError("Several transactions share an endpoint. Establish their order first.")
        require(None not in (current["balance"], prior["balance"]), "Missing adjacent balance")
        delta = current["balance"] - prior["balance"]
        residual = delta - current["reported_change"] if current["reported_change"] is not None else None
        links = [r["source_url"] for r in (prior, current)]
        report["comparisons"].append(dict(prior_row=prior["row"], current_row=current["row"],
            change_units=delta, change_pct=100 * delta / prior["balance"] if prior["balance"] else None,
            residual_units=residual, distinct_source_links=all(links) and len(set(links)) == 2,
            reconciled=residual == 0 if residual is not None else None))
    report["observed_pairs"] = len(report["comparisons"])
    report["status"] = ("empty" if not ordered else "single_observation" if not report["comparisons"]
                        else "partial_comparison" if report["observed_pairs"] < args.pairs
                        else "observed_comparison")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--entity", required=True)
    parser.add_argument("--coin", required=True)
    parser.add_argument("--pairs", default=1, type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args), default=str, allow_nan=False))
    except (KeyError, ValueError, OSError, ArithmeticError, AttributeError, TypeError) as error:
        print(json.dumps(dict(status="insufficient_evidence", reason=str(error))))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()

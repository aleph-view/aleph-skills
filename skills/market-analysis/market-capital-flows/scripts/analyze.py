"""Stablecoin valuation and circulating balance changes from saved Aleph receipts."""

import argparse
import json
import math
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

from skill_inputs import data_directory, read_input


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def pct(value, base):
    if number(value) and number(base) and base > 0:
        return 100 * value / base


def read(value, folder=None):
    doc = read_input(value, folder)
    payload = doc["result"]
    for part in (doc, payload, payload.get("meta", {})):
        check(
            not any(part.get(k) for k in ("error", "partial", "truncated", "has_more")),
            "Incomplete receipt. Narrow the request or retrieve complete evidence.",
        )
    stamp = doc.get("queried_at") or doc.get("saved_at")
    check(isinstance(stamp, str), "Missing retrieval timestamp")
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    check(when.utcoffset() is not None, "A UTC offset is required")
    doc["at"] = when.timestamp()
    doc["dataset_id"] = doc["dataset_id"].removeprefix("data:")
    return doc


SUPPLY = "market.coin_charts.circulating_supply_range"
CATEGORIES = "market.categories.markets"
GLOBAL = "market.global.market"


def options(parser):
    parser.add_argument(
        "--max-skew-min", type=int, default=10, help="Maximum separation of paired observations in minutes"
    )
    parser.add_argument("--last", type=int, help="Last N reported rows per series before validation")
    parser.add_argument(
        "--stable-category", choices=("stablecoins", "usd-stablecoin"), default="stablecoins"
    )


def stable_cap(board, benchmark, category, skew):
    rows = [r for r in board["result"]["categories"] if r.get("id") == category]
    if not rows:
        return dict(category=category, status="category_unavailable")
    check(len(rows) == 1, "Duplicate category")
    row = rows[0]
    cap = row.get("market_cap")
    check(cap is None or number(cap) and cap >= 0, "Invalid valuation")
    result = dict(
        category=category,
        cap_usd=cap,
        updated_at=row.get("updated_at"),
        reported_cap_change_24h=row.get("market_cap_change_24h"),
        dominance_pct=None,
        basis="valuation_only",
        status="unpaired",
    )
    if row.get("updated_at") is None:
        result["status"] = "missing_category_time"
        return result
    stamp = datetime.fromisoformat(row["updated_at"].replace("Z", "+00:00"))
    check(stamp.utcoffset() is not None, "Category needs a timezone")
    check(stamp.timestamp() <= board["at"], "Category date follows retrieval")
    if benchmark and benchmark["result"]["market"]:
        (market,) = benchmark["result"]["market"]
        other = market.get("updated_at")
        total = (market.get("total_market_cap") or {}).get("usd")
        if other is None:
            result["status"] = "missing_global_time"
            return result
        check(type(other) is int and 0 < other <= benchmark["at"], "Invalid global source epoch")
        result.update(global_cap_usd=total, global_updated_s=other, skew_s=abs(other - stamp.timestamp()))
        if result["skew_s"] > skew * 60:
            result["status"] = "unmatched_times"
        elif not number(total) or total <= 0 or cap is None or cap > total:
            result["status"] = "invalid_or_missing_value"
        else:
            result.update(status="paired", dominance_pct=pct(cap, total))
    return result


def collect(docs):
    groups = {}
    for doc in docs:
        check(doc["dataset_id"] == SUPPLY, "Expected a category board, global benchmark or supply range")
        asset = doc["params"]["id"]
        check(isinstance(asset, str) and asset.strip(), "Supply needs an exact coin ID")
        rows = groups.setdefault(asset, {})
        for row in doc["result"]["supply"]:
            epoch = row.get("timestamp_ms")
            check(type(epoch) is int and 1230768000000 <= epoch <= doc["at"] * 1000,
                  "Expected a historical timestamp in Unix milliseconds")
            day = datetime.fromtimestamp(epoch / 1000, timezone.utc).date()
            check(day not in rows, "Use a single observation per UTC day and disjoint receipts")
            rows[day] = row
    return groups


def balance(value):
    if type(value) not in (float, int, str):
        return None
    try:
        x = Decimal(str(value))
    except InvalidOperation:
        return None
    return x if x.is_finite() and x >= 0 else None


def summarize(asset, rows, last):
    dates = sorted(rows)[-last:] if last else sorted(rows)
    values = [balance(rows[day].get("supply")) for day in dates]
    opening = values[0] if values else None
    closing = values[-1] if values else None
    delta = closing - opening if len(dates) > 1 and None not in (opening, closing) else None
    skipped = [str(day) for day, value in zip(dates, values) if value is None]
    return dict(
        metric="supply", asset=asset, unit="token units",
        received=len(rows), selected=len(dates), valid=len(dates) - len(skipped),
        dates_utc=list(map(str, dates)), timestamps_ms=[rows[day]["timestamp_ms"] for day in dates],
        missing_calendar_dates=sum((b - a).days - 1 for a, b in zip(dates, dates[1:])),
        omitted=skipped, omission_reasons={d: "missing_or_invalid" for d in skipped},
        shortfall=max(0, (last or 0) - len(dates)),
        first=opening, latest=closing, change=delta,
        change_pct=float(100 * delta / opening) if opening and delta is not None else None,
        elapsed_days=(dates[-1] - dates[0]).days if len(dates) > 1 else None,
    )


def analyze(docs, args):
    check(args.last is None or args.last > 0, "Positive observation count required")
    check(args.max_skew_min >= 0, "Nonnegative time tolerance required")
    boards = [d for d in docs if d["dataset_id"] == CATEGORIES]
    benchmarks = [d for d in docs if d["dataset_id"] == GLOBAL]
    check(len(benchmarks) <= len(boards) <= 1, "Pair one optional global benchmark with one category board")
    groups = collect(d for d in docs if d["dataset_id"] not in (GLOBAL, CATEGORIES))
    out = dict(
        scope="separate_observed_series", selection="per_series_before_validation",
        series=[summarize(k, rows, args.last) for k, rows in groups.items()],
        max_skew_min=args.max_skew_min,
        evidence=[
            dict(dataset=d["dataset_id"], result_id=d["result_id"], retrieved_s=d["at"],
                 receipt_params=d["params"])
            for d in docs
        ],
    )
    if boards:
        out["stablecoin_valuation"] = stable_cap(
            boards[0], benchmarks[0] if benchmarks else None, args.stable_category, args.max_skew_min
        )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--add", action="append", default=[], metavar="ID")
    options(parser)
    args = parser.parse_args()
    try:
        folder = data_directory(args.receipt)
        docs = [read(args.receipt)] + [read(key, folder) for key in args.add]
        print(json.dumps(analyze(docs, args), default=str, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

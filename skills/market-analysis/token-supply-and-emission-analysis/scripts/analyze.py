"""Supply stocks and exact-window changes from one saved dataset."""
import argparse
import json
from decimal import Decimal, InvalidOperation

from datetime import datetime

from skill_inputs import data_directory, read_input


def quantity(value):
    if value is None:
        return None
    try:
        x = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Invalid token quantity") from exc
    if not x.is_finite() or x < 0:
        raise ValueError("Invalid token quantity")
    return x


def pct(part, base):
    if part is not None and base is not None and base > 0:
        return 100 * part / base


def observed_at(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("A source timestamp needs a time zone")
    return stamp


def analyze(doc, asset, bounds=None):
    key = doc["dataset_id"].removeprefix("data:")
    body = doc["result"]
    if any(d.get(k) for d in (doc, body, body.get("meta", {}))
           for k in ("partial", "truncated", "error", "has_more")):
        raise ValueError("Incomplete receipt")
    saved = doc.get("saved_at") or doc.get("queried_at")
    cutoff = observed_at(saved) if saved is not None else None
    result = dict(asset=asset, dataset=key, receipt=doc.get("result_id"))
    if key == "market.coins.markets":
        if bounds:
            raise ValueError("A current stock has no historical window")
        matches = [row for row in body["coins"] if row["id"] == asset]
        if not matches:
            return dict(result, status="asset_absent")
        if len(matches) != 1:
            raise ValueError("Duplicate coin ID")
        row, = matches
        as_of = row.get("last_updated")
        if as_of is not None:
            stamp = observed_at(as_of)
            if cutoff and stamp > cutoff:
                raise ValueError("Source time follows retrieval")
        c, t, m = (quantity(row.get(k)) for k in ("circulating_supply", "total_supply", "max_supply"))
        conflict = any(a is not None and b is not None and a > b for a, b in ((c, t), (t, m), (c, m)))
        return dict(result, as_of=row.get("last_updated"), circulating=c, total=t, maximum=m,
                    circulating_pct_total=None if conflict else pct(c, t),
                    total_pct_maximum=None if conflict else pct(t, m),
                    headroom=None if conflict or None in (t, m) else m - t,
                    status="inconsistent" if conflict else
                    "partial" if None in (c, t, m, row.get("last_updated")) else "observed")
    if key not in ("market.coin_charts.total_supply_range", "market.coin_charts.circulating_supply_range"):
        raise ValueError("Expected market stocks or a supply range")
    if doc["params"]["id"] != asset or not bounds or not 0 < bounds[0] < bounds[1]:
        raise ValueError("Check coin ID and increasing Unix milliseconds")
    points = {}
    for row in body["supply"]:
        time = row["timestamp_ms"]
        if type(time) is not int or time in points:
            raise ValueError("Invalid or duplicate timestamp")
        if cutoff and time > cutoff.timestamp() * 1000:
            raise ValueError("Observation follows retrieval")
        points[time] = quantity(row.get("supply"))
    opening, closing = (points.get(t) for t in bounds)
    delta = None if None in (opening, closing) else closing - opening
    return dict(result, window_ms=bounds, opening=opening, closing=closing, net_change=delta,
                change_pct=pct(delta, opening), status="missing_boundary" if delta is None else "observed")


def compare(current, previous):
    if any(x["dataset"] != "market.coins.markets" or x["status"] not in ("observed", "partial")
           or not x["as_of"] for x in (current, previous)) or current["asset"] != previous["asset"]:
        raise ValueError("Need comparable dated stocks for one asset")
    a, b = (observed_at(x["as_of"]) for x in (previous, current))
    if a >= b:
        raise ValueError("Snapshot source times must advance")
    changes = {}
    for field in ("circulating", "total"):
        old, new = previous[field], current[field]
        delta = None if None in (old, new) else new - old
        changes[field] = dict(net_change=delta, change_pct=pct(delta, old))
    return dict(previous=previous, current=current, elapsed_seconds=(b-a).total_seconds(), changes=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt")
    parser.add_argument("--asset", required=True)
    parser.add_argument("--window-ms", type=int, nargs=2)
    parser.add_argument("--previous")
    args = parser.parse_args()
    try:
        result = analyze(read_input(args.receipt), args.asset, args.window_ms)
        if args.previous:
            previous = read_input(args.previous, data_directory(args.receipt))
            result = compare(result, analyze(previous, args.asset))
        print(json.dumps(result, default=str, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        parser.error(str(exc))

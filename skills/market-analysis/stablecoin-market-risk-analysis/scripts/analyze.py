"""Compare spot and rolling peg deviations on a named panel of stablecoins."""

import argparse
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation

from skill_inputs import data_directory, read_input


def check(condition, message):
    if not condition:
        raise ValueError(message)


def amount(value):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Expected a decimal quantity") from exc
    check(number.is_finite() and number >= 0, "Invalid amount")
    return number


def timestamp(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    check(t.utcoffset() is not None, "Missing time zone")
    return t


def change(first, last):
    delta = last - first if first is not None and last is not None else None
    return dict(first=first, last=last, change=delta,
                change_pct=100 * delta / first if delta is not None and first else None)


def deviation(quote, reference):
    return 10000 * (quote - reference) / reference if quote is not None else None


def concentration(assets):
    caps = {key: row.get("market_cap_usd") for key, row in assets.items()}
    if len(caps) < 2 or None in caps.values() or sum(caps.values()) <= 0:
        return None
    total = sum(caps.values())
    return dict(total_usd=total, share_pct={key: 100 * value / total for key, value in caps.items()},
                hhi=sum((value / total) ** 2 for value in caps.values()))


def observation(row, target, threshold, retrieved):
    stamp = row.get("last_updated")
    if stamp is None:
        return dict(status="missing_source_time")
    check(timestamp(stamp) <= retrieved, "Future source update")
    price, low, high, units, cap = (
        amount(row.get(k)) for k in ("current_price", "low_24h", "high_24h", "circulating_supply", "market_cap")
    )
    bps = deviation(price, target)
    complete = low is not None and high is not None
    valid = complete and low <= high and (price is None or low <= price <= high)
    worst = max(abs(deviation(low, target)), abs(deviation(high, target))) if valid else None
    return dict(
        status="observed" if bps is not None and units is not None else "partial",
        as_of=stamp, symbol=row.get("symbol"), units=units, market_cap_usd=cap,
        price_usd=price, reference_usd=target, deviation_bps=bps,
        outside_band=abs(bps) > threshold if threshold is not None and bps is not None else None,
        low_24h_usd=low, high_24h_usd=high,
        range_status="observed" if valid else "inconsistent" if complete else "incomplete",
        worst_absolute_24h_bps=worst,
    )


def board(doc, references, args):
    check(doc["dataset_id"].removeprefix("data:") == "market.coins.markets", "Expected a coin market page")
    check(doc["params"].get("vs_currency") == "usd", "USD quotes required")
    result = doc["result"]
    for part in (doc, result, result.get("meta", {})):
        check(not any(part.get(t) for t in ("error", "partial", "truncated", "has_more")),
              "Retrieve a complete saved page")
    rows = result["coins"]
    check(doc.get("row_count", len(rows)) == len(rows), "Page count mismatch")
    at = doc.get("saved_at") or doc.get("queried_at")
    retrieved = timestamp(at)
    assets = {}
    for key, target in references.items():
        matches = [row for row in rows if row["id"] == key]
        check(len(matches) <= 1, "Duplicate coin ID")
        assets[key] = (observation(matches[0], target, args.band_bps, retrieved) if matches
                       else dict(status="absent_on_page"))
    times = [timestamp(row["as_of"]) for row in assets.values() if "as_of" in row]
    skew = (max(times) - min(times)).total_seconds() if times else None
    aligned = skew is not None and skew <= args.max_skew_min * 60

    def rank(field):
        keys = [key for key, row in assets.items() if row.get(field) is not None]
        if not aligned or len(keys) < 2:
            return None
        return sorted(keys, key=lambda key: (-abs(assets[key][field]), key))

    return dict(
        result_id=doc["result_id"], retrieved_at=at, scope="selected_ids_on_received_page",
        page=doc["params"].get("page"), received=len(rows), source_gap_s=skew,
        within_tolerance=aligned, assets=assets, by_absolute_deviation=rank("deviation_bps"),
        by_worst_absolute_24h=rank("worst_absolute_24h_bps"),
        panel_concentration=concentration(assets) if aligned else None,
        unassessed=[k for k, row in assets.items() if row.get("deviation_bps") is None],
    )


def compare(before, after):
    changes = {}
    for key, new in after["assets"].items():
        old = before["assets"][key]
        if "as_of" not in old or "as_of" not in new:
            changes[key] = dict(status="missing_endpoint")
            continue
        elapsed = (timestamp(new["as_of"]) - timestamp(old["as_of"])).total_seconds()
        check(elapsed > 0, "Source times must advance for each comparison")
        changes[key] = dict(elapsed_s=elapsed, units=change(old["units"], new["units"]),
                            opening_bps=old["deviation_bps"], closing_bps=new["deviation_bps"])
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--reference-usd", nargs=2, action="append", required=True, metavar=("ID", "USD"))
    parser.add_argument("--band-bps")
    parser.add_argument("--max-skew-min", type=int, default=10)
    parser.add_argument("--previous")
    args = parser.parse_args()
    try:
        args.band_bps = amount(args.band_bps)
        check(args.max_skew_min >= 0, "Nonnegative collection tolerance required")
        references = {k: amount(v) for k, v in args.reference_usd}
        check(len(references) == len(args.reference_usd) and all(k.strip() and v for k, v in references.items()),
              "Provide one positive fixed USD target per exact coin ID")
        current = board(read_input(args.receipt), references, args)
        report = dict(band_bps=args.band_bps, max_skew_min=args.max_skew_min, current=current)
        if args.previous:
            earlier = board(read_input(args.previous, data_directory(args.receipt)), references, args)
            report.update(previous=earlier, changes=compare(earlier, current))
        print(json.dumps(report, default=str, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

"""Calculate a starting health factor boundary from two fixed-unit price series."""
import argparse
from datetime import datetime
from decimal import Decimal, localcontext
from fractions import Fraction
import json
from pathlib import Path
import re

from skill_inputs import data_directory

HOUR = 3600
INTERVALS = 168


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate field in a saved result")
        result[key] = value
    return result


def series(path, coin, role, hours):
    require(re.fullmatch(r"[a-f0-9]{32}\.json", path.name), "Use the original saved result filename")
    # Read the source decimals directly so close minima and ties survive the comparison.
    doc = json.loads(path.read_bytes(), parse_float=Decimal, object_pairs_hook=unique_fields)
    require(doc["result_id"] == path.stem, "Receipt does not match its filename")
    require(doc["dataset_id"].removeprefix("data:") == "market.coin_charts.market_chart_range",
            "Use the historical chart range dataset")
    for obj in (doc, doc["result"], doc["result"].get("meta", {})):
        require(not any(obj.get(k) for k in ("error", "partial", "truncated", "has_more")),
                "Incomplete saved result")
    params = doc["params"]
    require(params["id"] == coin and params["vs_currency"] == "usd", "Wrong coin or quote currency")
    saved = datetime.fromisoformat(doc["saved_at"].replace("Z", "+00:00"))
    require(saved.utcoffset() is not None, "Use a receipt with a time zone")
    begin, end = params["from"], params["to"]
    require(type(begin) is int and type(end) is int
            and 0 <= begin <= hours[0] < hours[-1] <= end <= saved.timestamp(),
            "Requested window is outside the observed chart range")
    rows = doc["result"]["prices"]
    require(isinstance(rows, list), "Expected hourly price rows")
    values = {}
    for row in rows:
        stamp, value = row["timestamp_ms"], row.get("price")
        require(type(stamp) is int and stamp % (1000 * HOUR) == 0,
                "Use UTC hour marks in milliseconds")
        hour = stamp // 1000
        require(begin <= hour <= end and hour not in values, "Duplicate or out-of-range observation")
        if value is not None:
            require(type(value) in (int, Decimal) and Decimal(value).is_finite() and value > 0,
                    "Every quoted USD price must be finite and positive")
        values[hour] = Fraction(value) if value is not None else None
    outside = sorted(t for t in values if t < hours[0] or t > hours[-1])
    missing = [t for t in hours if values.get(t) is None]
    evidence = dict(role=role, coin_id=coin, id=doc["result_id"], dataset=doc["dataset_id"],
                    saved_at=doc["saved_at"], requested_from_s=begin, requested_to_s=end,
                    received=len(values), excluded_s=outside, missing_or_null_s=missing)
    return values, evidence


def decimal(value):
    return format(Decimal(value.numerator) / value.denominator, "f")


def analyze(args):
    require(args.start > 0 and args.start % HOUR == 0 and args.end - args.start == INTERVALS * HOUR,
            "Use two UTC hour marks exactly 168 hours apart in Unix seconds")
    require(0 <= args.places <= 12, "Choose zero to twelve decimal places")
    require(re.fullmatch(r"[a-f0-9]{32}", args.debt), "Use the saved debt chart ID")
    require(args.collateral_id != args.debt_id and all(re.fullmatch(r"[a-z0-9][a-z0-9._-]*", x)
            for x in (args.collateral_id, args.debt_id)), "Specify distinct coin IDs for the two roles")
    primary = Path(args.receipt)
    require(primary.stem != args.debt, "Use separate receipts for the two roles")
    hours = range(args.start, args.end + HOUR, HOUR)
    c, first = series(primary, args.collateral_id, "collateral", hours)
    debt_file = data_directory(args.receipt) / (args.debt + ".json")
    d, second = series(debt_file, args.debt_id, "debt", hours)
    matched = {t for t in hours if c.get(t) is not None and d.get(t) is not None}
    intervals = sum(t in matched and t + HOUR in matched for t in hours[:-1])
    result = dict(status="partial", evidence=[first, second], basis="fixed_units_and_threshold",
                  start_s=args.start, end_inclusive_s=args.end, required_intervals=INTERVALS,
                  matched_marks=len(matched), matched_intervals=intervals,
                  stress=None, actual_health_factor=None, liquidation=None, available_liquidity=None)
    if len(matched) != len(hours):
        return result

    # Quoted prices are only external references. The fixed threshold and units cancel.
    coverage = {t: (c[t] / c[args.start]) / (d[t] / d[args.start]) for t in hours}
    minimum = min(coverage.values())
    tied = [t for t in hours if coverage[t] == minimum]
    lower = 1 / minimum
    # On a discrete grid the next admissible value must exceed even an exact grid point.
    scale = 10 ** args.places
    smallest = (lower.numerator * scale // lower.denominator) + 1
    grid_value = format(Decimal(smallest).scaleb(-args.places), "f")
    worst = tied[0]
    result.update(status="complete_scenario", stress=dict(
        opening_collateral_usd=decimal(c[args.start]), opening_debt_usd=decimal(d[args.start]),
        first_worst_collateral_usd=decimal(c[worst]), first_worst_debt_usd=decimal(d[worst]),
        worst_marks_s=tied, minimum_health_multiplier=decimal(minimum),
        closing_health_multiplier=decimal(coverage[args.end]),
        opening_factor_operator=">", exclusive_boundary_exact=str(lower),
        exclusive_boundary_approx=decimal(lower), places=args.places,
        least_grid_factor=grid_value,
        repay_original_debt_units_pct=decimal(100 * (1 - minimum)),
        add_original_collateral_units_pct=decimal(100 * (lower - 1)),
        limitation="Historical hourly reference prices only. No oracle, wallet or execution evidence."))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("receipt", help="Saved USD price file for the collateral asset")
    parser.add_argument("--debt", required=True, help="Saved USD chart result ID for the debt asset")
    parser.add_argument("--collateral-id", required=True)
    parser.add_argument("--debt-id", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--places", type=int, default=6, help="Decimal places for the starting factor grid")
    args = parser.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 60
            print(json.dumps(analyze(args), allow_nan=False))
    except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError, OSError) as exc:
        parser.error(str(exc))

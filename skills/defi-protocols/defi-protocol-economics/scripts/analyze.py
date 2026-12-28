"""Estimate gross swap fees over three closed UTC days of one Ethereum Uniswap V3 pool."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re
from skill_inputs import data_directory, read_input

HOUR = 3600
DAY = 24 * HOUR
PERIOD = 3 * DAY


def require(condition, message):
    if not condition:
        raise ValueError(message)


def address(value):
    require(isinstance(value, str) and re.fullmatch(r"0x[0-9a-fA-F]{40}", value), "Invalid Ethereum address")
    return value.lower()


def read(path, expected, chart=False):
    # Retain the original decimal representation of each hourly USD volume.
    doc = json.loads(path.read_bytes(), parse_float=Decimal) if chart else read_input(str(path))
    require(doc["result_id"] == path.stem and re.fullmatch("[a-f0-9]{32}", path.stem),
            "Use an original saved receipt with its result ID as the filename")
    require(doc["dataset_id"].removeprefix("data:") == expected, "Wrong dataset for this input")
    for obj in (doc, doc["result"], doc["result"].get("meta", {})):
        require(not any(obj.get(k) for k in ("error", "partial", "truncated", "has_more")),
                "Incomplete saved document")
    saved = datetime.fromisoformat(doc["saved_at"].replace("Z", "+00:00"))
    require(saved.utcoffset() is not None, "Missing retrieval time zone")
    return doc, saved.timestamp()


def estimate(args):
    primary = Path(args.receipt)
    require(re.fullmatch("[a-f0-9]{32}", args.candles), "Use a saved candle result ID")
    info, info_at = read(primary, "onchain:pools:info")
    chart, chart_at = read(data_directory(args.receipt) / (args.candles + ".json"),
                           "onchain:charts:pool_ohlcv", chart=True)
    require(0 < args.start < args.end <= min(info_at, chart_at)
            and args.end - args.start == PERIOD and args.start % DAY == 0,
            "Select three consecutive closed days at UTC midnight in Unix seconds")
    pool, = info["result"]["pools"]
    context, = chart["result"]["context"]
    scope = chart["params"]
    require(scope["network"] == info["params"]["network"] == "eth", "Select Ethereum on both reads")
    target = address(args.pool)
    require(target == address(info["params"]["address"]) == address(pool["address"])
            == address(scope["pool_address"]), "Pool mismatch")
    require(pool["resource_type"] == "pool" and pool["resource_id"].lower() == "eth_" + target,
            "Wrong network or pool identity")
    if pool.get("pool_created_at"):
        created = datetime.fromisoformat(pool["pool_created_at"].replace("Z", "+00:00"))
        require(created.utcoffset() is not None and created.timestamp() <= args.start,
                "The window predates the pool")
    require(pool["relationships"]["dex"]["data"]["id"] == "uniswap_v3", "Expected a Uniswap V3 pool")
    base, quote = (address(context[side]["address"]) for side in ("base", "quote"))
    require(base != quote and address(scope["token"]) == base, "Select the explicit base token address")
    for leg, token in (("base_token", base), ("quote_token", quote)):
        require(pool["relationships"][leg]["data"]["id"].lower() == "eth_" + token, "Token pair mismatch")
    require(scope["timeframe"] == "hour" and scope["aggregate"] == "1" and scope["currency"] == "usd"
            and scope["include_empty_intervals"] is False, "Require unfilled one-hour USD candles")
    before = scope["before_timestamp"]
    require(type(before) is int and args.end - 1 <= before < chart_at, "Use a cutoff covering the last closed hour")
    require(type(scope["limit"]) is int and len(chart["result"]["candles"]) <= scope["limit"] <= 1000,
            "Inconsistent candle limit")
    tier = pool.get("pool_fee_percentage")
    require(isinstance(tier, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", tier), "Missing or invalid fee tier")
    pct = Decimal(tier)
    require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", args.fee_pct)
            and 0 < pct < 100 and pct == Decimal(args.fee_pct), "Fee tier differs from the selected percentage")
    label = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%\s*$", pool.get("name") or "")
    require(not label or Decimal(label[1]) == pct, "Conflicting fee tier in pool name")

    volumes = {}
    for row in chart["result"]["candles"]:
        opening, value = row["timestamp"], row.get("volume")
        require(type(opening) is int and opening > 0 and opening % HOUR == 0 and opening <= before
                and opening + HOUR <= chart_at, "Invalid or unclosed hourly candle")
        require(opening not in volumes, "Duplicate hourly candle")
        require(value is None or (type(value) in (int, Decimal) and Decimal(value).is_finite() and value >= 0),
                "Invalid USD turnover")
        volumes[opening] = value

    days = []
    previous = None
    for start in range(args.start, args.end, DAY):
        hours = range(start, start + DAY, HOUR)
        missing = [hour for hour in hours if volumes.get(hour) is None]
        turnover = None if missing else sum(volumes[t] for t in hours)
        daily_fee = None if missing else turnover * pct / 100
        change = 100 * (daily_fee - previous) / previous if previous and daily_fee is not None else None
        days.append(dict(date=datetime.fromtimestamp(start, timezone.utc).date().isoformat(),
                         valid_hours=24 - len(missing), missing_or_null_openings_s=missing,
                         turnover_usd=turnover, conditional_gross_fee_usd=daily_fee,
                         change_vs_previous_day_pct=change))
        previous = daily_fee
    valid = sum(day["valid_hours"] for day in days)
    complete = valid == PERIOD // HOUR
    total = sum(day["turnover_usd"] for day in days) if complete else None
    gross = total * pct / 100 if complete else None
    for day in days:
        day["share_of_modeled_fees_pct"] = 100 * day["conditional_gross_fee_usd"] / gross if gross else None
    scenario = None
    if args.target_fees_usd is not None:
        require(re.fullmatch(r"[0-9]{1,36}(?:\.[0-9]{1,20})?", args.target_fees_usd)
                and Decimal(args.target_fees_usd) > 0, "Use a positive plain USD target")
        goal = Decimal(args.target_fees_usd)
        scenario = dict(target_usd=goal, required_turnover_usd=100 * goal / pct,
                        modeled_surplus_usd=gross - goal if complete else None,
                        target_met=gross >= goal if complete else None)
    return dict(status="complete_scenario" if complete else "partial",
                basis="single_pool_constant_tier_scenario", network="eth", pool=target,
                dex="uniswap_v3", base=base, quote=quote, fee_percentage=pct,
                start_s=args.start, end_exclusive_s=args.end, required_hours=PERIOD // HOUR,
                valid_hours=valid, received=len(volumes), chart_cutoff_s=before,
                excluded_outside_window=sum(not args.start <= t < args.end for t in volumes),
                days=days, turnover_usd=total, conditional_gross_fee_usd=gross, fee_target=scenario,
                settled_fees_usd=None, retained_revenue_usd=None, incentives_usd=None, realized_yield_pct=None,
                evidence=[{"dataset": d["dataset_id"], "id": d["result_id"], "saved_at": d["saved_at"]}
                          for d in (info, chart)],
                limitation="Assumes the observed tier applied throughout. No settlement, recipient or protocol total.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("receipt")
    parser.add_argument("--candles", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--fee-pct", required=True)
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--target-fees-usd", help="Optional total gross fee target in USD for the three-day period")
    args = parser.parse_args()
    try:
        with localcontext() as ctx:
            ctx.prec = 70
            print(json.dumps(estimate(args), default=str, allow_nan=False))
    except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError, OSError, OverflowError) as exc:
        parser.error(str(exc))

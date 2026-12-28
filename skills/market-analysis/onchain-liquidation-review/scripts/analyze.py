"""Reconcile one observed backstop transfer and subsequent close activity with two spot marks."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
import re
import sys

from skill_inputs import data_directory, read_input


def check(value, detail):
    if not value:
        raise ValueError(detail)


def instant(value):
    dt = datetime.fromisoformat(value)
    check(dt.utcoffset() is not None, "Missing time zone")
    return dt.astimezone(timezone.utc)


def amount(value):
    check(isinstance(value, str) and re.fullmatch(r"[0-9]{1,22}(?:\.[0-9]{1,22})?", value),
          "Use plain positive decimal text")
    result = Decimal(value)
    check(result > 0, "Nonpositive size or value")
    return result


def fields(pairs):
    data = dict(pairs)
    check(len(pairs) == len(data), "Duplicate field")
    return data


def verify(doc, cutoff):
    check(instant(doc["saved_at"]) <= cutoff, "Receipt saved after cutoff")
    check(not any(row.get(k) for row in (doc, doc["result"])
                  for k in ("error", "partial", "truncated")), "Incomplete receipt")


def two_marks(chart, key, time_ms):
    params = chart["params"]
    check(params["id"] == key and params["vs_currency"] == "usd", "Wrong USD spot history")
    prices = {}
    for row in chart["result"]["prices"]:
        clock = row["timestamp_ms"]
        check(type(clock) is int and params["from"] * 1000 <= clock <= params["to"] * 1000
              and clock <= instant(chart["saved_at"]).timestamp() * 1000 and clock not in prices,
              "Conflicting or out-of-range spot observation")
        prices[clock] = row["price"]
    first = time_ms // 3600000 * 3600000
    points = []
    for clock in (first, first + 3600000):
        price = prices.get(clock)
        check(type(price) in (int, float) and Decimal(str(price)).is_finite() and price > 0,
              "Missing positive USD spot mark at an hourly boundary")
        points.append((clock, Decimal(str(price))))
    return points


def read_groups(data):
    check(set(data) == {"venue", "symbol", "coin", "asset", "start_ms", "end_ms", "received",
                        "rows", "groups", "capped", "role"}, "Unexpected summary fields")
    check(data["venue"] == "hyperliquid" and data["role"] == "protocol_counterparty",
          "Require an independently verified protocol counterparty")
    check(data["capped"] is False and type(data["rows"]) is int and 1 <= data["rows"] < 2000,
          "A capped or empty page cannot isolate this episode")
    lo, hi = data["start_ms"], data["end_ms"]
    check(type(lo) is type(hi) is int and lo > 0 and 0 < hi - lo <= 604800000
          and hi <= instant(data["received"]).timestamp() * 1000, "Invalid interval")
    groups = data["groups"]
    check(isinstance(groups, list) and 1 <= len(groups) <= data["rows"], "Missing activity")
    previous = lo - 1
    total = 0
    parsed = []
    for i, row in enumerate(groups):
        check(isinstance(row, list) and len(row) == 5, "Specify five group fields")
        at, label, count, units, value = row
        check(type(at) is int and previous < at < hi and type(count) is int and count > 0,
              "Invalid group time, order or count")
        if i == 0:
            check(label in ("backstop_long", "backstop_short") and count == 1,
                  "Expected one explicitly classified backstop transfer")
            direction = label.split("_")[1]
        else:
            check(label == "close_" + direction, "Conflicting direction or additional takeover")
        total += count
        previous = at
        parsed.append((at, count, amount(units), amount(value)))
    check(total == data["rows"], "Unreconciled activity count")
    return parsed, direction


def review(args):
    cutoff = instant(args.as_of)
    chart = read_input(args.chart, dataset="market.coin_charts.market_chart_range")
    venue = read_input(args.venue, data_directory(args.chart), "market.derivatives.exchange_details")
    for doc in (chart, venue):
        verify(doc, cutoff)
    data = json.loads(args.episode, object_pairs_hook=fields)
    groups, direction = read_groups(data)
    check(instant(data["received"]) <= cutoff, "Episode after cutoff")
    check(venue["params"]["id"] == data["venue"] and venue["params"]["include_tickers"] == "unexpired"
          and len(venue["result"]["exchanges"]) == 1, "Incorrect exchange selection")
    matches = [v for v in venue["result"]["tickers"] if v.get("symbol") == data["symbol"]]
    check(len(matches) == 1 and matches[0]["base"] == data["coin"]
          and matches[0]["coin_id"] == data["asset"] and matches[0]["contract_type"] == "perpetual"
          and matches[0]["expired_at"] is None and matches[0]["target"] == "USDC"
          and ":" not in data["coin"] and data["symbol"] == data["coin"] + "-USD",
          "Verify the default perpetual, underlying and reported target")
    start, _, size, gross = groups[0]
    check(1 <= args.follow_seconds <= 3600 and start + args.follow_seconds * 1000 <= data["end_ms"],
          "Choose a covered follow-up window between one second and one hour")
    closes = [row for row in groups[1:] if row[0] < start + args.follow_seconds * 1000]
    closed = sum((v[2] for v in closes), Decimal(0))
    value = sum((v[3] for v in closes), Decimal(0))
    entry = gross / size
    average = value / closed if closed else None
    change = (average / entry - 1) * 10000 if average else None
    marks = two_marks(chart, data["asset"], start)
    return dict(status="observed_counterparty_activity", venue=data["venue"], symbol=data["symbol"],
                source_ids=[chart["result_id"], venue["result_id"]], received=data["received"],
                underlying=data["asset"], transfer_ms=start, position_side=direction,
                backstop_base_units=size, transfer_quote_per_base=entry, transfer_quote_value=gross,
                follow_seconds=args.follow_seconds, ordinary_close_count=sum(r[1] for r in closes),
                close_units_seen=closed, close_to_transfer_pct=100 * closed / size if closed else None,
                close_quote_per_base=average, price_change_bps=change,
                spot_revaluations=[dict(time_ms=t, usd_per_base=price, value_usd=price * size)
                                   for t, price in marks],
                spot_mark_change_usd=size * (marks[1][1] - marks[0][1]),
                victim_count=None, market_share=None, settled_profit=None, lot_match=None,
                limitations="One backstop observation. Later closes are separate activity. Hourly spot marks are external references.")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("chart")
    parser.add_argument("--venue", required=True)
    parser.add_argument("--episode", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--follow-seconds", type=int, default=60)
    try:
        with localcontext() as ctx:
            ctx.prec = 50
            print(json.dumps(review(parser.parse_args()), default=str, allow_nan=False))
    except (TypeError, KeyError, IndexError, ValueError, AttributeError, ArithmeticError, OSError) as error:
        print(json.dumps(dict(status="insufficient_evidence", reason=str(error))))
        sys.exit(2)


if __name__ == "__main__":
    main()

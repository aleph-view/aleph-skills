"""Compare anonymous perpetual turnover shares with the venue's matched basket."""
import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import json
import re
import sys

from skill_inputs import read_input


class EvidenceError(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise EvidenceError(reason)


def fields(items):
    data = dict(items)
    check(len(items) == len(data), "Duplicate field")
    return data


def schema(data, names):
    check(type(data) is dict and set(data) == set(names.split()), "Pass only the specified aggregate fields")


def label(value):
    check(type(value) is str and 0 < len(value) <= 80 and value.strip() == value and value.isprintable(),
          "Invalid market identity")
    return value


def integer(value, minimum=0):
    check(type(value) is int and minimum <= value < 10**14, "Invalid count or timestamp")
    return value


def positive(value):
    check(type(value) in (str, int, float) and re.fullmatch(r"\d{1,32}(?:\.\d{1,32})?", str(value)),
          "Use ordinary positive decimal amounts")
    result = Decimal(str(value))
    check(result > 0, "Require positive turnover")
    return result


def utc(stamp):
    t = datetime.fromisoformat(stamp)
    check(t.utcoffset() is not None, "Specify a timezone")
    return t.astimezone(timezone.utc)


def event(ms):
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=integer(ms, 1))


def fixed(value):
    return format(value, ".8f")


def sample(text):
    s = json.loads(text, object_pairs_hook=fields)
    schema(s, "exchange name target target_coin received start_ms end_ms first_ms last_ms "
              "basket_first_ms basket_last_ms returned distinct at_limit instruments outside markets")
    for k in ("exchange", "name", "target", "target_coin"):
        label(s[k])
    count = integer(s["returned"], 1)
    check(count <= 2000 and s["at_limit"] is (count == 2000), "Inconsistent page limit")
    check(integer(s["distinct"], 1) == count, "Resolve repeated or missing executions")
    check(type(s["markets"]) is list and 2 <= len(s["markets"]) <= 8, "Choose two to eight native markets")
    outside = integer(s["outside"])
    others = integer(s["instruments"], 1) - len(s["markets"])
    check(0 <= others <= outside and bool(others) == bool(outside), "Inconsistent market coverage")
    matched = 0
    bases, coins = set(), set()
    for item in s["markets"]:
        schema(item, "native coin symbol count turnover")
        base, coin = label(item["native"]), label(item["coin"])
        check(re.fullmatch(r"[A-Z][A-Z0-9]{0,14}", base) and item["symbol"] == base + "-USD"
              and coin != s["target_coin"] and base != s["target"], "Expected native linear markets")
        check(base not in bases and coin not in coins, "Repeated basket member")
        bases.add(base)
        coins.add(coin)
        check(type(item["turnover"]) is str, "Use exact decimal strings for execution turnover")
        positive(item["turnover"])
        matched += integer(item["count"], 1)
    check(matched + outside == count, "Counts do not reconcile")
    start, first, head, tail, last, end = (event(s[k]) for k in
        ("start_ms", "first_ms", "basket_first_ms", "basket_last_ms", "last_ms", "end_ms"))
    check(start <= first <= head <= tail <= last < end <= utc(s["received"])
          and end-start <= timedelta(days=7), "Invalid observation window")
    check(outside or (first == head and last == tail), "Inconsistent basket boundaries")
    return s


def benchmark(doc, s, cutoff):
    saved = utc(doc["saved_at"])
    received = utc(s["received"])
    check(max(saved, received) <= cutoff, "Evidence later than cutoff")
    first, last = event(s["basket_first_ms"]), event(s["basket_last_ms"])
    check(max(abs(saved-first), abs(saved-last)) <= timedelta(hours=24),
          "Venue observation too far from basket executions")
    data = doc["result"]
    check(re.fullmatch("[a-f0-9]{32}", doc["result_id"]) and not any(d.get(k) for d in (doc, data)
          for k in ("partial", "truncated", "has_more", "error")), "Incomplete venue evidence")
    check(doc["params"]["id"] == s["exchange"] and doc["params"]["include_tickers"] == "unexpired"
          and len(data["exchanges"]) == 1 and data["exchanges"][0]["name"] == s["name"],
          "Venue or ticker selection mismatch")
    values = {}
    for m in s["markets"]:
        base = m["native"]
        found = [(i, r) for i, r in enumerate(data["tickers"])
                 if r.get("symbol") == m["symbol"] or r.get("base") == base or r.get("coin_id") == m["coin"]]
        check(len(found) == 1, "Missing or ambiguous perpetual")
        i, row = found[0]
        check(row["symbol"] == m["symbol"] and row["base"] == base and row["coin_id"] == m["coin"]
              and row["contract_type"] == "perpetual" and row["expired_at"] is None and not row.get("rwa_id")
              and row["target"] == s["target"] and row["target_coin_id"] == s["target_coin"],
              "Contract, quote target or expiry mismatch")
        traded = event(integer(row["last_traded"], 1)*1000)
        check(timedelta(0) <= saved-traded <= timedelta(minutes=5), "Stale or future venue ticker")
        values[base] = (i, traded, positive(row["converted_volume"]["usd"]))
    check(len({t for _, t, _ in values.values()}) == 1, "Venue tickers differ in observation time")
    relation = "before" if saved < first else "after" if saved > last else "within"
    return values, relation


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt")
    p.add_argument("--sample", required=True)
    p.add_argument("--as-of", required=True)
    args = p.parse_args()
    s = sample(args.sample)
    doc = read_input(args.receipt, dataset="market.derivatives.exchange_details")
    values, relation = benchmark(doc, s, utc(args.as_of))
    observed = {m["native"]: positive(m["turnover"]) for m in s["markets"]}
    venue = {k: v[2] for k, v in values.items()}
    sizes = {m["native"]: m["count"] for m in s["markets"]}
    total, reference = sum(observed.values()), sum(venue.values())
    rows = []
    for k in sorted(observed, key=lambda x: (-observed[x], x)):
        own, other = 100*observed[k]/total, 100*venue[k]/reference
        rows.append(dict(native=k, ticker_index=values[k][0], fills=sizes[k],
                         turnover_quote=format(observed[k], "f"), venue_24h_usd=format(venue[k], "f"),
                         sample_pct=fixed(own), venue_pct=fixed(other), difference_pp=fixed(own-other)))

    def leaders(volumes):
        return sorted(k for k, v in volumes.items() if v == max(volumes.values()))

    return dict(status="sample_only", full_window=None, at_limit=s["at_limit"], returned=s["returned"],
                distinct=s["distinct"], instruments=s["instruments"], outside=s["outside"],
                basket_fills=sum(sizes.values()), requested_ms=s["end_ms"]-s["start_ms"],
                observed_span_ms=s["last_ms"]-s["first_ms"],
                basket_span_ms=s["basket_last_ms"]-s["basket_first_ms"],
                benchmark_relative_to_basket=relation, venue_saved_at=doc["saved_at"],
                venue_ticker_time=next(iter(values.values()))[1].isoformat(),
                basket_turnover_quote=format(total, "f"), venue_basket_24h_usd=format(reference, "f"),
                sample_leaders=leaders(observed), venue_leaders=leaders(venue),
                sample_hhi=fixed(sum((100*x/total)**2 for x in observed.values())),
                venue_hhi=fixed(sum((100*x/reference)**2 for x in venue.values())), markets=rows)


if __name__ == "__main__":
    try:
        with localcontext() as context:
            context.prec = 100
            print(json.dumps(main(), allow_nan=False))
    except (KeyError, IndexError, ValueError, TypeError, OSError, AttributeError, ArithmeticError, RecursionError) as exc:
        reason = str(exc) if type(exc) is EvidenceError else "Missing or invalid evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

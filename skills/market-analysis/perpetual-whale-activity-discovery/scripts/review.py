"""Compare anonymous execution size bands with an earlier perpetual contract's turnover."""
import argparse
from datetime import datetime, timezone, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
import json
import re
import sys

from skill_inputs import read_input


class EvidenceError(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise EvidenceError(reason)


def utc(text):
    value = datetime.fromisoformat(text)
    require(value.utcoffset() is not None, "Missing time zone")
    return value.astimezone(timezone.utc)


def positive(value):
    require(type(value) in (str, int, float) and len(str(value)) <= 50, "Invalid quantity")
    amount = Decimal(str(value))
    require(amount.is_finite() and amount > 0 and abs(amount.as_tuple().exponent) <= 50,
            "Require positive finite quantities")
    return Fraction(amount)


def integer(value, minimum=0):
    require(type(value) is int and minimum <= value < 10**15, "Invalid count or elapsed time")
    return value


def display(x):
    with localcontext() as c:
        c.prec = 16
        return format(Decimal(x.numerator) / Decimal(x.denominator), "f")


def fields(pairs):
    require(len(pairs) == len(dict(pairs)), "Duplicate input field")
    return dict(pairs)


def aggregate(text):
    sample = json.loads(text, object_pairs_hook=fields)
    keys = ("exchange name native base unit coin symbol target target_coin kind "
            "received lag_us span_ms returned distinct step bins").split()
    require(isinstance(sample, dict) and set(sample) == set(keys), "Supply aggregate fields only")
    require(all(isinstance(sample[k], str) and sample[k].strip() == sample[k]
                and sample[k].isprintable() and sample[k] for k in keys[:10]), "Incomplete market key")
    base = sample["base"]
    require(re.fullmatch("[A-Z0-9]+", base) and sample["native"] == sample["unit"] == base
            and sample["symbol"] == base + "-USD" and sample["kind"] == "perpetual",
            "Need a native perpetual and sizes in its base asset")
    count = integer(sample["distinct"], 1)
    require(count == integer(sample["returned"], 1), "Resolve repeated or omitted executions")
    require(isinstance(sample["bins"], list) and sample["bins"], "Missing size bands")
    prior = -1
    total = 0
    for band in sample["bins"]:
        require(isinstance(band, list) and len(band) == 2 and integer(band[0]) > prior,
                "Bands must be unique and ordered")
        prior = band[0]
        total += integer(band[1], 1)
    require(total == count, "Band counts do not match")
    return sample


def benchmark(doc, s, args):
    data = doc["result"]
    require(doc["result_id"] and not any(d.get(k) for d in (doc, data)
            for k in ("partial", "error", "truncated", "has_more")), "Incomplete saved snapshot")
    params = doc["params"]
    require(params["id"] == s["exchange"] and params["include_tickers"] == "unexpired"
            and len(data["exchanges"]) == 1 and data["exchanges"][0]["name"] == s["name"],
            "Check venue and ticker selection")
    matches = [(i, row) for i, row in enumerate(data["tickers"]) if row["symbol"] == s["symbol"]]
    require(len(matches) == 1, "Missing or duplicate contract")
    index, row = matches[0]
    require((row["base"], row["coin_id"], row["target"], row["target_coin_id"], row["contract_type"])
            == (s["base"], s["coin"], s["target"], s["target_coin"], s["kind"])
            and row["expired_at"] is None and not row.get("rwa_id"), "Contract mismatch")
    saved = utc(doc["saved_at"])
    received = utc(s["received"])
    last = received - timedelta(microseconds=integer(s["lag_us"]))
    first = last - timedelta(milliseconds=integer(s["span_ms"]))
    require(s["distinct"] != 1 or first == last, "One execution cannot span two times")
    age = (saved - datetime.fromtimestamp(integer(row["last_traded"], 1), timezone.utc)).total_seconds()
    require(0 <= age <= args.max_age and saved < first and received <= utc(args.as_of)
            and (last - saved).total_seconds() <= args.max_gap, "Stale, overlapping or misordered evidence")
    def base_equivalent(key):
        return positive(row["converted_volume"][key]) / positive(row["converted_last"][key])
    qty = base_equivalent("usd")
    require(abs(base_equivalent("btc") - qty) * 10000 <= qty,
            "Turnover conversions differ by more than one basis point")
    return qty / 86400, dict(row_index=index, trade_age_seconds=age,
                             gap_to_last_seconds=(last - saved).total_seconds())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--sample", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--max-age", type=int, default=300)
    parser.add_argument("--max-gap", type=int, default=86400)
    parser.add_argument("--seconds", default="1")
    args = parser.parse_args()
    s = aggregate(args.sample)
    doc = read_input(args.receipt, dataset="market.derivatives.exchange_details")
    second, timing = benchmark(doc, s, args)
    step, seconds = positive(s["step"]), positive(args.seconds)
    threshold = second * seconds
    above = uncertain = 0
    for i, n in s["bins"]:
        if i * step > threshold:
            above += n
        elif (i + 1) * step > threshold:
            uncertain += n
    top = s["bins"][-1][0]
    return dict(status="sample_only", **timing, base=s["base"], sample_size=s["distinct"],
                span_ms=s["span_ms"], average_base_equivalent_per_second=display(second),
                threshold_seconds=display(seconds), threshold_base_equivalent=display(threshold),
                largest_in_average_seconds=dict(lower_inclusive=display(step * top / second),
                                                upper_exclusive=display(step * (top + 1) / second)),
                definitely_above=above, unresolved=uncertain, at_or_below=s["distinct"] - above - uncertain,
                any_above=True if above else None if uncertain else False, complete_window=None)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except (KeyError, IndexError, ValueError, TypeError, OSError, AttributeError, ArithmeticError, RecursionError) as exc:
        message = str(exc) if type(exc) is EvidenceError else "Missing or invalid evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=message)))
        sys.exit(2)

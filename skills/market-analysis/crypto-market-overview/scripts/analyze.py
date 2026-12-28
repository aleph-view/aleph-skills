"""Crypto market overview from saved Aleph receipts."""

import argparse
import json
import math
from statistics import median
from datetime import datetime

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


HOUR = 3_600_000
DAY = 24 * HOUR
GLOBAL = "market.global.market"
CAP = "market.global.market_cap_chart"
MOOD = "market.global.fear_and_greed"


def options(parser):
    parser.add_argument(
        "--days", type=int, action="append", help="Exact lookback, repeat for more horizons"
    )


def snapshot(doc):
    rows = doc["result"]["market"]
    if not rows:
        return {"status": "empty"}
    check(len(rows) == 1, "Expected one global observation")
    row = rows[0]
    cap = (row.get("total_market_cap") or {}).get("usd")
    vol = (row.get("total_volume") or {}).get("usd")
    check(all(v is None or number(v) and v >= 0 for v in (cap, vol)), "Invalid global totals")
    c = row.get("market_cap_change_percentage_24h_usd")
    v = row.get("volume_change_percentage_24h_usd")
    turnover = pct(vol, cap)
    prior = None
    if number(turnover) and number(c) and number(v) and min(c, v) > -100:
        prior = turnover * (100 + c) / (100 + v)
    shares = row.get("market_cap_percentage") or {}
    btc, eth = shares.get("btc"), shares.get("eth")
    check(all(v is None or number(v) and 0 <= v <= 100 for v in (btc, eth)), "Invalid dominance")
    rest = 100 - btc - eth if number(btc) and number(eth) and btc + eth <= 100 else None
    stamp = row.get("updated_at")
    check(stamp is None or number(stamp) and 0 < stamp <= doc["at"], "Invalid source update")
    age = doc["at"] - stamp if number(stamp) else None
    return dict(
        updated_at=stamp,
        age_s=age,
        cap_usd=cap,
        volume_24h_usd=vol,
        cap_change_pct=c,
        volume_change_pct=v,
        turnover_pct=turnover,
        implied_cap_change_usd=cap * c / (100 + c) if number(cap) and number(c) and c > -100 else None,
        cap_change_basis="valuation_only",
        volume_basis="rolling_24h",
        implied_previous_turnover_pct=prior,
        turnover_change_pp=turnover - prior if prior is not None else None,
        dominance_pct={"btc": btc, "eth": eth, "other": rest},
        sentiment=row.get("fear_and_greed_index"),
    )


def index(rows, field, cutoff):
    points = {}
    for row in rows:
        t = row.get("timestamp_ms")
        check(
            type(t) is int and 0 < t <= cutoff * 1000 and t not in points, "Invalid or duplicate timestamp"
        )
        value = row.get(field)
        check(value is None or (number(value) and value >= 0), "Invalid historical measure")
        points[t] = value
    return points


def window(points, days, step):
    end = max(points)
    start = end - days * DAY if days else min(points)
    observed = sorted(t for t in points if start <= t <= end)
    valid = [t for t in observed if points[t] is not None]
    gaps = [(a, b) for a, b in zip(valid, valid[1:]) if b - a > step]
    full = end > start and start in valid and end in valid and not gaps
    return valid, dict(
        start_ms=start,
        end_ms=end,
        observed=len(observed),
        valid=len(valid),
        exact_start=start in valid,
        max_step_ms=step,
        gap_count=len(gaps),
        largest_gap_ms=max((b - a for a, b in gaps), default=0),
        continuous=full,
        status="complete" if full else "partial",
    )


def trend(caps, volume, days, step):
    if not caps:
        return {"status": "empty"}
    times, result = window(caps, days, step)
    start, end = result["start_ms"], result["end_ms"]
    first, last = caps.get(start), caps[end]
    result.update(
        initial_cap_usd=first,
        final_cap_usd=last,
        cap_change_pct=None,
        observed_max_drawdown_pct=None,
        latest_vs_peak_pct=None,
    )
    if first and last is not None and end > start:
        result["cap_change_pct"] = pct(last - first, first)
    # A missed observation may hide a peak or trough. Keep the endpoint comparison separate.
    if result["continuous"] and len(times) >= 2 and first:
        peak = high = low = times[0]
        worst = 0
        for t in times:
            if caps[t] > caps[peak]:
                peak = t
            loss = pct(caps[t] - caps[peak], caps[peak])
            if loss < worst:
                worst, high, low = loss, peak, t
        result.update(
            observed_max_drawdown_pct=worst,
            peak_ms=high,
            trough_ms=low,
            latest_vs_peak_pct=pct(last - caps[peak], caps[peak]),
        )
    aligned = [volume[t] for t in times if volume.get(t) is not None]
    # At most one observation per trailing 24h interval, working back from the endpoint.
    before = []
    boundary = end - DAY
    for t in reversed(times):
        if t <= boundary and volume.get(t) is not None:
            before.append(volume[t])
            boundary = t - DAY
    typical = median(before) if before else None
    latest = volume.get(end) if last is not None else None
    result.update(
        aligned_volume_count=len(aligned),
        median_volume_24h_usd=median(aligned) if aligned else None,
        volume_basis="rolling_24h_levels_only",
        volume_24h_usd=latest,
        prior_nonoverlap_count=len(before),
        prior_median_usd=typical,
        volume_vs_prior_median_pct=pct(latest - typical, typical) if number(latest) and typical else None,
    )
    return result


def sentiment(points, days):
    if not points:
        return {"status": "empty"}
    times, result = window(points, days, DAY)
    last = points[result["end_ms"]]
    sample = [points[t] for t in times]
    check(all(v <= 100 for v in sample), "Index outside 0–100")
    result.update(value=last, percentile_le=None, change_points=None)
    if last is not None and len(sample) > 1:
        result["percentile_le"] = pct(sum(v <= last for v in sample), len(sample))
        if result["exact_start"]:
            result["change_points"] = last - sample[0]
    return result


def analyze(docs, args, previous):
    by_source = {d["dataset_id"]: d for d in docs}
    check(
        len(by_source) == len(docs) and by_source.keys() <= {CAP, GLOBAL, MOOD},
        "Supply one receipt per global series",
    )
    days = args.days or [None]
    check(all(d is None or 1 <= d <= 36500 for d in days), "Lookback must be 1–36500 days")
    out = {}
    if GLOBAL in by_source:
        out["snapshot"] = snapshot(by_source[GLOBAL])
    if CAP in by_source:
        d = by_source[CAP]
        check(d["params"].get("vs_currency", "usd") == "usd", "USD required")
        interval = HOUR if str(d["params"]["days"]) == "1" else DAY
        caps = index(d["result"]["market_caps"], "market_cap", d["at"])
        volumes = index(d["result"]["volumes"], "volume_24h", d["at"])
        out["trend"] = trend(caps, volumes, days[0], interval)
        if len(days) > 1:
            out["other_trends"] = {n: trend(caps, volumes, n, interval) for n in days[1:]}
    if MOOD in by_source:
        d = by_source[MOOD]
        scores = index(d["result"]["observations"], "value", d["at"])
        out["sentiment_history"] = sentiment(scores, days[0])
        if len(days) > 1:
            out["other_sentiment"] = {n: sentiment(scores, n) for n in days[1:]}
    if CAP in by_source and MOOD in by_source:
        out["same_history_end"] = bool(caps and scores and max(caps) == max(scores))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--add", action="append", default=[], metavar="ID")
    options(parser)
    args = parser.parse_args()
    folder = data_directory(args.receipt)
    docs = [read(args.receipt)] + [read(key, folder) for key in args.add]
    previous = [read(key, folder) for key in getattr(args, "previous", [])]
    if hasattr(args, "max_skew_min"):
        check(args.max_skew_min >= 0, "Nonnegative time tolerance required")
    report = analyze(docs, args, previous)
    report["evidence"] = [
        dict(dataset=d["dataset_id"], result_id=d["result_id"], retrieved_s=d["at"], params=d["params"])
        for d in docs + previous
    ]
    print(json.dumps(report, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()

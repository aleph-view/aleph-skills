"""Compare rolling USD turnover and circulating cap with earlier daily observations."""
import argparse
import json
import math
from bisect import bisect_right
from statistics import median

from skill_inputs import read_input

DAY = 86400000
FIVE_MINUTES = 300000


def series(rows, key, end):
    values = {}
    for row in rows:
        t, v = row.get("timestamp_ms"), row.get(key)
        if type(t) is int and t <= end and type(v) in (int, float) and math.isfinite(v) and v >= 0:
            values[t] = v
    return values


def change(now, prior):
    if now is not None and prior is not None and prior > 0:
        return (now / prior - 1) * 100


def analyze(doc, coin, end, days):
    if doc["params"].get("id") != coin or doc["params"].get("vs_currency") != "usd":
        raise ValueError("Expected the selected coin's USD chart")
    volumes = series(doc["result"]["volumes"], "volume_24h", end)
    caps = series(doc["result"]["market_caps"], "market_cap", end)
    times = sorted(volumes.keys() | caps.keys())
    def observation(t):
        v, c = volumes.get(t), caps.get(t)
        return dict(timestamp_ms=t, volume_24h_usd=v, circulating_cap_usd=c,
                    volume_to_cap_pct=100 * v / c if v is not None and c else None)
    result = dict(coin_id=coin, receipt=doc["result_id"], cutoff_ms=end, current=None,
                  previous_day=None, previous_days=[], requested_baseline_days=days, valid_baseline_days=0,
                  median_prior_volume_to_cap_pct=None, empirical_percentile=None,
                  volume_change_usd=None, volume_change_pct=None, cap_change_pct=None, volume_to_cap_change_pp=None)
    if not times:
        return result
    spacing = median(b-a for a,b in zip(times,times[1:])) if len(times) > 1 else FIVE_MINUTES
    if end-times[-1] > min(DAY, max(FIVE_MINUTES, spacing)):
        return result
    now = result["current"] = observation(times[-1])
    ratios = []
    for day in range(1, days + 1):
        target = times[-1] - day * DAY
        index = bisect_right(times, target) - 1
        if index < 0 or target - times[index] > FIVE_MINUTES:
            continue
        old = observation(times[index])
        result["previous_days"].append(dict(days_back=day, **old))
        ratio = old["volume_to_cap_pct"]
        if ratio is not None:
            ratios.append(ratio)
        if day == 1:
            result["previous_day"] = old
            if now["volume_24h_usd"] is not None and old["volume_24h_usd"] is not None:
                result["volume_change_usd"] = now["volume_24h_usd"] - old["volume_24h_usd"]
            result["volume_change_pct"] = change(now["volume_24h_usd"], old["volume_24h_usd"])
            result["cap_change_pct"] = change(now["circulating_cap_usd"], old["circulating_cap_usd"])
            if ratio is not None and now["volume_to_cap_pct"] is not None:
                result["volume_to_cap_change_pp"] = now["volume_to_cap_pct"] - ratio
    result["valid_baseline_days"] = len(ratios)
    if len(ratios) >= 3:
        result["median_prior_volume_to_cap_pct"] = median(ratios)
        if now["volume_to_cap_pct"] is not None:
            result["empirical_percentile"] = 100 * sum(r <= now["volume_to_cap_pct"] for r in ratios) / len(ratios)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--end", type=int, required=True, help="UTC Unix seconds")
    parser.add_argument("--days", type=int, default=7)
    args = parser.parse_args()
    if not 1 <= args.days <= 90:
        parser.error("Expected 1 to 90 prior days")
    doc = read_input(args.primary, dataset="market.coin_charts.market_chart_range")
    print(json.dumps(analyze(doc, args.coin, args.end * 1000, args.days), allow_nan=False))


if __name__ == "__main__":
    main()

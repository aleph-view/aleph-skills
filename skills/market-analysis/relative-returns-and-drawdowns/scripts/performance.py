"""Measure an observed USD price path and compare returns at aligned endpoints."""
import argparse
import json
import math
from bisect import bisect_left
from statistics import median

from skill_inputs import data_directory, read_input

DATASET = "market.coin_charts.market_chart_range"
DAY = 86400000


def prices(doc, coin, cutoff):
    params = doc["params"]
    if params.get("id") != coin or params.get("vs_currency") != "usd":
        raise ValueError(f"Expected USD price history for {coin}")
    points = {}
    for row in doc["result"]["prices"]:
        t, value = row.get("timestamp_ms"), row.get("price")
        if type(t) is int and t <= cutoff and type(value) in (float, int) and math.isfinite(value) and value > 0:
            points[t] = value
    return sorted(points.items())


def cadence(points):
    if len(points) > 1:
        return median(b[0] - a[0] for a, b in zip(points, points[1:]))


def drawdown(points):
    peak = bottom = high = points[0]
    worst = 0
    for point in points:
        if point[1] > high[1]:
            high = point
        change = 100 * (point[1] / high[1] - 1)
        if change < worst:
            worst, peak, bottom = change, high, point
    regained = next((t for t, p in points if t > bottom[0] and p >= peak[1]), None) if worst else None
    return dict(drawdown_pct=worst, peak_ms=peak[0], peak_usd=peak[1], trough_ms=bottom[0],
                trough_usd=bottom[1], first_regained_peak_ms=regained,
                end_vs_drawdown_peak_pct=100 * (points[-1][1] / peak[1] - 1))


def relative_intervals(asset, benchmark, asset_step, benchmark_step, tolerance):
    """Locate the strongest positive and negative excess returns over comparable adjacent samples."""
    best = worst = None
    count = 0
    previous_index = None
    for pos, (stamp, value) in enumerate(asset):
        index = bisect_left(benchmark, stamp, key=lambda point: point[0])
        nearby = range(max(0, index - 1), min(len(benchmark), index + 1))
        current = min(nearby, key=lambda i: abs(benchmark[i][0] - stamp), default=None)
        if current is None or abs(benchmark[current][0] - stamp) > tolerance:
            previous_index = None
            continue
        if previous_index is not None and current == previous_index + 1:
            old_stamp, old_value = asset[pos - 1]
            b0, b1 = benchmark[previous_index], benchmark[current]
            if stamp - old_stamp <= 1.5 * min(asset_step, DAY) and b1[0] - b0[0] <= 1.5 * min(benchmark_step, DAY):
                count += 1
                asset_pct = 100 * (value / old_value - 1)
                bench_pct = 100 * (b1[1] / b0[1] - 1)
                excess = asset_pct - bench_pct
                row = dict(start_ms=old_stamp, end_ms=stamp, benchmark_start_ms=b0[0], benchmark_end_ms=b1[0],
                           asset_return_pct=asset_pct, benchmark_return_pct=bench_pct, excess_pp=excess)
                if excess > 0 and (best is None or excess > best["excess_pp"]):
                    best = row
                if excess < 0 and (worst is None or excess < worst["excess_pp"]):
                    worst = row
        previous_index = current
    return dict(comparable_intervals=count, largest_outperformance=best, largest_underperformance=worst)


def window(points, benchmarks, start, end, peg):
    obs = [p for p in points if start <= p[0] <= end]
    step = cadence(points)
    tolerance = min(step or 0, DAY, (end - start) / 10)
    result = dict(requested_start_ms=start, requested_end_ms=end, observed_points=len(obs),
                  median_spacing_ms=step, observation_start=obs[0] if obs else None,
                  observation_end=obs[-1] if obs else None, gap_count=None, observed_drawdown=None,
                  return_pct=None, benchmarks={})
    if len(obs) < 2:
        result["coverage"] = "insufficient_points"
        return result
    result["gap_count"] = sum(b[0] - a[0] > 1.5 * min(step, DAY) for a,b in zip(obs, obs[1:]))
    result["observed_drawdown"] = drawdown(obs)
    aligned = obs[0][0] - start <= tolerance and end - obs[-1][0] <= tolerance
    result["coverage"] = ("partial_endpoints" if not aligned else
                          "sampled_with_gaps" if result["gap_count"] else "sampled")
    first, last = obs[0], obs[-1]
    if peg is not None:
        deviations = [(t, 100 * (p / peg - 1)) for t,p in obs]
        worst = max(deviations, key=lambda x:abs(x[1]))
        result["peg"] = dict(usd=peg, end_deviation_pct=deviations[-1][1],
                             largest_absolute_deviation_ms=worst[0], signed_deviation_at_extreme_pct=worst[1])
    asset_gross = last[1] / first[1]
    if aligned:
        result["return_pct"] = 100 * (asset_gross - 1)
    for coin, all_points in benchmarks.items():
        series = [p for p in all_points if start <= p[0] <= end]
        bench_step = cadence(all_points) or 0
        match_limit = min(300000, bench_step / 2, step / 2)
        intervals = relative_intervals(obs, series, step, bench_step, match_limit)
        pair = [min(series, key=lambda p: abs(p[0] - x[0]), default=None) for x in (first, last)]
        if (not aligned or any(p is None or abs(p[0] - x[0]) > match_limit for p,x in zip(pair, (first,last)))
                or pair[0][0] >= pair[1][0]):
            result["benchmarks"][coin] = dict(coverage="unaligned", **intervals)
            continue
        gross = pair[1][1] / pair[0][1]
        result["benchmarks"][coin] = dict(coverage="aligned", start=pair[0], end=pair[1],
                                          return_pct=100 * (gross - 1), excess_pp=100 * (asset_gross - gross),
                                          pair_return_pct=100 * (asset_gross / gross - 1),
                                          **intervals)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--start", type=int, required=True, help="UTC Unix seconds")
    parser.add_argument("--end", type=int, required=True)
    parser.add_argument("--benchmark", nargs=2, action="append", default=[], metavar=("COIN", "RECEIPT"))
    parser.add_argument("--peg-usd", type=float)
    args = parser.parse_args()
    if args.start >= args.end or (args.peg_usd is not None and not (math.isfinite(args.peg_usd) and args.peg_usd > 0)):
        parser.error("Use increasing bounds and a positive finite peg")
    start, end = args.start * 1000, args.end * 1000
    doc = read_input(args.primary, dataset=DATASET)
    points = prices(doc, args.coin, end)
    benchmarks = {}
    receipts = {args.coin: doc["result_id"]}
    for coin, ref in args.benchmark:
        if coin in receipts:
            parser.error("Each benchmark must have a distinct ID")
        bench = read_input(ref, data_directory(args.primary), DATASET)
        benchmarks[coin] = prices(bench, coin, end)
        receipts[coin] = bench["result_id"]
    result = dict(coin_id=args.coin, currency="usd", receipts=receipts,
                  period=window(points, benchmarks, start, end, args.peg_usd))
    if end-start > DAY:
        result["last_24h"] = window(points, benchmarks, end-DAY, end, args.peg_usd)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()

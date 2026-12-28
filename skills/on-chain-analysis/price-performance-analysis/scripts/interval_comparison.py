"""Compare USD price performance across aligned intervals in one DEX pool."""
from math import log
from statistics import stdev

from review import (DEFAULT_HORIZONS, HORIZONS, candle_coverage, candle_parser, endpoint,
                    pct, period_comparison, run_method, study)


def describe(bars, start, end, step):
    period = endpoint(bars, start, end, step)
    opening, closing = period["open_usd"], period["close_usd"]
    period.update(change_usd=closing-opening if closing is not None and opening is not None else None,
                  high_usd=None, low_usd=None, closing_distance_from_high_pct=None,
                  volatility_pct_per_bar=None, volatility_return_count=0)
    if len(bars) != (end-start)//step:
        return period
    if bars and all(hi is not None and lo is not None and lo <= hi
                    and all(lo <= val <= hi for val in (op, cl) if val is not None)
                    for op, cl, hi, lo in bars.values()):
        high = max(row[2] for row in bars.values())
        period.update(high_usd=high, low_usd=min(row[3] for row in bars.values()),
                      closing_distance_from_high_pct=pct(closing, high) if closing is not None else None)
    closes = [bars[t][1] for t in sorted(bars)]
    if len(closes) >= 2 and all(c is not None for c in closes):
        returns = [log(b) - log(a) for a, b in zip(closes, closes[1:])]
        period["volatility_return_count"] = len(returns)
        if len(returns) >= 2:
            period["volatility_pct_per_bar"] = 100 * stdev(returns)
    return period


def calculate(args, pages):
    start, end, step = args.start, args.end, args.step
    history_start = start-(end-start) if args.previous else start
    bars, current, report = study(args, pages, "interval_comparison", history_start, extrema=True)
    now = describe(current, start, end, step)
    metrics = report["measurements"]
    metrics["current"] = now
    metrics["holding_periods"] = period_comparison(current, start, end, step, args.horizons)
    if now["return_pct"] is not None:
        report["findings"].append(dict(statement=f"The period return was {now['return_pct']:+.2f}%.",
                                       measurement_ref="/measurements/current"))
    if args.previous:
        prior = {t: row for t, row in bars.items() if t < start}
        prev = describe(prior, history_start, start, step)
        metrics["previous"] = prev
        report["coverage_and_limitations"]["previous"] = candle_coverage(prior, history_start, start, step)
        for key, field in (("return_pct", "return_change_pp"),
                           ("volatility_pct_per_bar", "volatility_change_pp_per_bar")):
            a, b = now[key], prev[key]
            metrics[field] = a-b if a is not None and b is not None else None
    return report


if __name__ == "__main__":
    parser = candle_parser(__doc__)
    parser.add_argument("--previous", action="store_true", help="Compare the preceding window of equal duration.")
    parser.add_argument("--horizons", nargs="+", choices=tuple(HORIZONS), default=DEFAULT_HORIZONS)
    run_method(parser, calculate)

"""Trace advances, drawdowns, recoveries and range crossings in one pool's ordered candles."""
from review import (candle_parser, concentration, consistency, downside, endpoint, epoch, movement,
                    reference_recovery, run_method, study, utc)


def level_test(level, extreme, closing, later_closes, above):
    def beyond(value):
        return value > level if above else value < level

    held = None
    returned_at = None
    if closing is not None and beyond(closing):
        held = 0
        for stamp, value in later_closes:
            if not beyond(value):
                returned_at = utc(stamp)
                break
            held += 1
    return dict(level_usd=level, crossed_intrabar=beyond(extreme) if extreme is not None else None,
                closed_beyond=beyond(closing) if closing is not None else None,
                consecutive_later_closes_beyond=held, first_close_back_at=returned_at)


def breakout(bars, event, end, step, lookback):
    start = event-lookback*step
    prior = [row for t, row in bars.items() if start <= t < event]
    result = dict(baseline_start=utc(start), event_open_at=utc(event), event_close_at=utc(event+step),
                  expected_prior_bars=lookback, observed_prior_bars=len(prior), upper=None, lower=None)
    if len(prior) != lookback or event not in bars:
        return dict(result, limitation="The prior window or the event candle is incomplete.")
    if not all(hi is not None and lo is not None and lo <= hi
               and all(lo <= x <= hi for x in (op, cl) if x is not None) for op, cl, hi, lo in prior):
        return dict(result, limitation="The prior trading range has missing or inconsistent prices.")
    opening, closing, high, low = bars[event]
    if high is not None and low is not None and (high < low or
            any(x < low or x > high for x in (opening, closing) if x is not None)):
        return dict(result, limitation="The event candle has inconsistent prices.")
    later = []
    for t in range(event+step, end, step):
        if t not in bars or bars[t][1] is None:
            break
        later.append((t+step, bars[t][1]))
    result.update(high_usd=high, low_usd=low, close_usd=closing,
                  later_closes_observed=len(later), later_closes_expected=(end-event-step)//step,
                  upper=level_test(max(r[2] for r in prior), high, closing, later, True),
                  lower=level_test(min(r[3] for r in prior), low, closing, later, False))
    return result


def calculate(args, pages):
    if min(args.top_n, args.rolling_bars, args.lookback_bars) <= 0:
        raise ValueError("Use a positive number of intervals.")
    history_start = args.start
    if args.event_at is not None:
        if not args.start <= args.event_at < args.end or args.event_at % args.step:
            raise ValueError("Choose a scheduled event candle opening within the study window.")
        history_start = min(history_start, args.event_at-args.lookback_bars*args.step)
    bars, current, report = study(args, pages, "price_path", history_start, extrema=True)
    metrics = report["measurements"]
    coverage = report["coverage_and_limitations"]
    limits = coverage["limitations"]
    period = endpoint(current, args.start, args.end, args.step)
    metrics.update(period=period, downside=None, movement=None, concentration=None, consistency=None)
    if args.event_at is not None:
        metrics["breakout"] = breakout(bars, args.event_at, args.end, args.step, args.lookback_bars)
    if coverage["missing_bar_ranges"] or coverage["invalid_close_times"]:
        limits.append("An incomplete sequence of closes leaves full-window path measurements unavailable.")
        return report
    closes = [(t+args.step, current[t][1]) for t in sorted(current)]
    if len(closes) >= 2:
        risk = downside(closes)
        metrics["downside"] = risk
        report["findings"].append(dict(
            statement=f"The deepest decline between scheduled closes was {risk['max_drawdown_pct']:.2f}%.",
            measurement_ref="/measurements/downside"))
    else:
        limits.append("A close-to-close drawdown requires at least two scheduled closes.")
    if args.peak_at is not None:
        metrics["reference_recovery"] = reference_recovery(closes, args.peak_at)
    if period["open_usd"] is not None:
        points = [(args.start, period["open_usd"]), *closes]
        metrics.update(movement=movement(points), consistency=consistency(points, args.rolling_bars),
                       concentration=concentration(points, args.top_n))
    else:
        limits.append("The first open is unavailable for full-period legs and upside contributions.")
    return report


if __name__ == "__main__":
    parser = candle_parser(__doc__)
    parser.add_argument("--event-at", type=epoch)
    parser.add_argument("--lookback-bars", type=int, default=6)
    parser.add_argument("--peak-at", type=epoch)
    parser.add_argument("--top-n", type=int, default=1)
    parser.add_argument("--rolling-bars", type=int, default=3)
    run_method(parser, calculate)

"""Compare the price move and traded value of one event with preceding equal-duration windows."""
from statistics import median

from review import candle_parser, endpoint, run_method, study, utc


def turnover(bars, start, end, step):
    values = [bars[t][2] for t in sorted(bars) if start <= t < end]
    expected = (end-start)//step
    usable = sum(v is not None for v in values)
    total = sum(values) if usable == expected else None
    return dict(start=utc(start), end=utc(end), expected_bars=expected,
                observed_volumes=usable, turnover_usd=total)


def calculate(args, pages):
    if args.baseline_windows <= 0:
        raise ValueError("Use at least one prior window.")
    duration = args.end-args.start
    history_start = args.start - args.baseline_windows*duration
    bars, current, report = study(args, pages, "joint_price_and_volume", history_start, volume=True)
    event = endpoint(current, args.start, args.end, args.step)
    event.update(turnover(current, args.start, args.end, args.step))
    prior = [turnover(bars, t, t+duration, args.step) for t in range(history_start, args.start, duration)]
    totals = [w["turnover_usd"] for w in prior if w["turnover_usd"] is not None]
    benchmark = median(totals) if len(totals) == len(prior) else None
    value = event["turnover_usd"]
    multiple = value/benchmark if benchmark and value is not None else None
    report["measurements"].update(event=event, prior_windows=prior, baseline_median_usd=benchmark,
                                  volume_multiple=multiple)
    limits = report["coverage_and_limitations"]["limitations"]
    if value is None or benchmark is None:
        limits.append("Missing or invalid turnover limits the volume comparison.")
    elif benchmark == 0:
        limits.append("The prior median turnover is zero; the multiple is undefined.")
    if event["return_pct"] is None:
        limits.append("A missing boundary price prevents measuring the event return.")
    elif multiple is not None:
        report["findings"].append(dict(
            statement=f"Price changed {event['return_pct']:+.2f}% with {multiple:.2f} times the prior median turnover.",
            measurement_ref="/measurements"))
    return report


if __name__ == "__main__":
    parser = candle_parser(__doc__)
    parser.add_argument("--baseline-windows", type=int, default=6)
    run_method(parser, calculate)

"""Build the price evidence needed to answer one DEX research question."""
import argparse
import json
from datetime import datetime
from itertools import groupby

from performance import DATASET, INTERVALS, collect, epoch, path_metrics, pct, utc
from skill_inputs import data_directory, read_input

HORIZONS = {"1h": 3600, "6h": 21600, "24h": 86400, "7d": 604800, "30d": 2592000}
DEFAULT_HORIZONS = ("1h", "6h", "24h", "7d")
FOCUSES = ("general", "return", "persistence", "drawdown", "recovery", "concentration", "horizons")


def default_end(primary, step, fresh):
    stamp = primary.get("observed_at") or primary.get("queried_at") or (primary.get("saved_at") if fresh else None)
    when = datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
    if when is None or when.utcoffset() is None:
        raise ValueError("No source observation time. Use --verified-capture-time if saved_at records the original live fetch, or supply dated candle evidence.")
    boundary = int(when.timestamp())
    before = primary["params"].get("before_timestamp")
    if before is not None:
        boundary = min(boundary, before + 1)
    return boundary // step * step


def endpoint(bars, start, end, step):
    opening = bars.get(start, (None, None))[0]
    closing = bars.get(end-step, (None, None))[1]
    return dict(start=utc(start), end=utc(end), open_usd=opening, close_usd=closing,
                return_pct=pct(closing, opening) if opening is not None and closing is not None else None)


def period_comparison(bars, start, end, step, horizons):
    result = {}
    for name in horizons:
        duration = HORIZONS[name]
        if duration % step or end-duration < start:
            result[name] = dict(return_pct=None, reason="Outside the study period or finer than the candle interval.")
            continue
        period = endpoint(bars, end-duration, end, step)
        if period["return_pct"] is None:
            period["reason"] = "A required boundary price is missing."
        result[name] = period
    return result


def movement(points):
    opening = points[0][1]
    result = {"largest_advance": None, "largest_decline": None}
    # Each leg is a run of strictly rising or strictly falling sampled prices.
    pairs = zip(points, points[1:])
    for sign, group in groupby(pairs, key=lambda p: (p[1][1] > p[0][1]) - (p[1][1] < p[0][1])):
        if sign == 0:
            continue
        leg = list(group)
        first, last = leg[0][0], leg[-1][1]
        change = pct(last[1], first[1])
        key = "largest_advance" if sign > 0 else "largest_decline"
        if result[key] is None or abs(change) > abs(result[key]["return_pct"]):
            result[key] = dict(start=utc(first[0]), end=utc(last[0]), return_pct=change,
                               cumulative_at_end_pct=pct(last[1], opening))
    # Always include both boundaries. Checkpoints summarize the path at observed closes.
    count = min(9, len(points))
    times = [points[i*(len(points)-1)//(count-1)] for i in range(count)]
    result["cumulative_checkpoints"] = [dict(at=utc(t), return_pct=pct(value, opening)) for t, value in times]
    return result


def downside(points):
    result = path_metrics(points)
    last_t, last = points[-1]
    high = max(value for _, value in points)
    last_peak_t = max(t for t, value in points if value == high)
    result.update(current_drawdown_pct=pct(last, high), current_underwater_seconds=last_t-last_peak_t,
                  peak_usd=None, trough_usd=None,
                  peak_to_trough_seconds=None, recovery_seconds_from_trough=None, underwater_seconds=None,
                  observed_underwater_seconds=0, recovery_status="no_drawdown", loss_retraced_pct=None)
    episodes, running_high, underwater = 0, points[0][1], False
    for _, value in points[1:]:
        if value < running_high and not underwater:
            episodes += 1
        underwater = value < running_high
        running_high = max(running_high, value)
    result["drawdown_events"] = episodes
    if result["trough_at"] is None:
        return result
    prices = dict(points)
    trough_t = epoch(result["trough_at"])
    peak = prices[epoch(result["peak_at"])]
    trough = prices[trough_t]
    # An equal-high revisit ends an earlier underwater spell. Date this decline from its last peak touch.
    peak_t = max(t for t, value in points if t < trough_t and value == peak)
    recovered = epoch(result["recovered_at"]) if result["recovered_at"] else None
    result.update(peak_at=utc(peak_t), peak_usd=peak, trough_usd=trough,
                  peak_to_trough_seconds=trough_t-peak_t,
                  observed_underwater_seconds=(recovered if recovered is not None else last_t)-peak_t)
    if recovered is not None:
        result.update(recovery_status="recovered", loss_retraced_pct=100.0,
                      recovery_seconds_from_trough=recovered-trough_t, underwater_seconds=recovered-peak_t)
    else:
        retraced = 100 * (last-trough) / (peak-trough)
        result.update(recovery_status="partial_rebound" if last > trough else "at_trough",
                      loss_retraced_pct=retraced)
    return result


def reference_recovery(points, peak_at):
    """Follow the first decline below a specified opening or close, up to its first recovery."""
    end, last = points[-1]
    price = dict(points).get(peak_at)
    result = dict(reference_at=utc(peak_at), reference_usd=price, recovered_at=None,
                  underwater_seconds=None, loss_retraced_pct=None)
    if price is None:
        return dict(result, status="reference_unavailable")
    later = [(t, v) for t, v in points if t > peak_at]
    if not later:
        return dict(result, status="no_later_observations")
    first_below = next((i for i, (_, v) in enumerate(later) if v < price), None)
    if first_below is None:
        return dict(result, status="held_reference")
    last_above = peak_at if first_below == 0 else later[first_below-1][0]
    recovery = next((t for t, v in later[first_below+1:] if v >= price), None)
    stop = recovery if recovery is not None else end
    trough_t, trough = min(((t, v) for t, v in later[first_below:] if t <= stop), key=lambda p: p[1])
    result.update(trough_at=utc(trough_t), trough_usd=trough, observed_underwater_seconds=stop-last_above,
                  ending_distance_pct=pct(last, price))
    if recovery is not None:
        return dict(result, status="recovered", recovered_at=utc(recovery), underwater_seconds=stop-last_above,
                    loss_retraced_pct=100.0)
    return dict(result, status="partial_rebound" if last > trough else "at_trough",
                loss_retraced_pct=100 * (last-trough) / (price-trough))


def consistency(points, rolling_bars=None):
    changes = [b[1]-a[1] for a, b in zip(points, points[1:])]
    positives, negatives = sum(n > 0 for n in changes), sum(n < 0 for n in changes)
    longest = max((sum(1 for _ in group) for up, group in groupby(changes, key=lambda n: n > 0) if up), default=0)
    result = dict(up=positives, down=negatives, flat=len(changes)-positives-negatives,
                  up_share_pct=100*positives/len(changes), down_share_pct=100*negatives/len(changes),
                  longest_rising_run=longest)
    if rolling_bars:
        values = [pct(points[i][1], points[i-rolling_bars][1]) for i in range(rolling_bars, len(points))]
        result["rolling"] = dict(bars=rolling_bars, windows=len(values), first_pct=values[0] if values else None,
                                 latest_pct=values[-1] if values else None, positive_windows=sum(v>0 for v in values))
    return result


def concentration(points, top_n):
    gains = [(i, b[1]-a[1]) for i, (a,b) in enumerate(zip(points, points[1:])) if b[1] > a[1]]
    total = sum(gain for _, gain in gains)
    ranked = sorted(gains, key=lambda pair: -pair[1])[:top_n]
    leaders = []
    for i, gain in ranked:
        start, opening = points[i]
        end, closing = points[i+1]
        leaders.append(dict(start=utc(start), end=utc(end), start_usd=opening, end_usd=closing,
                            gain_usd=gain, return_pct=pct(closing, opening), gross_upside_contribution_pct=100*gain/total))
    after = None
    if ranked:
        i = ranked[0][0]+1
        later = points[i+1:]
        if later:
            low_t, low = min(later, key=lambda pair: pair[1])
            after = dict(low_at=utc(low_t), lowest_later_close_usd=low,
                         lowest_later_change_pct=pct(low, points[i][1]),
                         ending_change_pct=pct(points[-1][1], points[i][1]))
    return dict(gross_gains_usd=total, positive_intervals=len(gains), top_n=top_n, intervals=leaders,
                top_n_gross_upside_contribution_pct=100*sum(gain for _, gain in ranked)/total if total else None,
                after_largest_gain=after)


def candle_coverage(bars, start, end, step):
    """Missing ranges contain candle opening times in [start, end)."""
    gaps = []
    next_open = start
    for timestamp in sorted(bars):
        if timestamp > next_open:
            gaps.append(dict(start=utc(next_open), end=utc(timestamp)))
        next_open = timestamp + step
    if next_open < end:
        gaps.append(dict(start=utc(next_open), end=utc(end)))
    return dict(expected_bars=(end-start)//step, closed_bars=len(bars), missing_bar_ranges=gaps,
                invalid_close_times=[utc(t+step) for t in sorted(bars) if bars[t][1] is None],
                limitations=[])


def review(pages, network, pool, token, side, timeframe="hour", aggregate=1, start=None, end=None,
           fresh_collection=False, focus="general", horizons=DEFAULT_HORIZONS, rolling_bars=3, top_n=1,
           peak_at=None):
    if not network or not pool or not token or side not in ("base", "quote"):
        raise ValueError("Research must supply the network, pool address, token address and base or quote side.")
    if focus not in FOCUSES or not horizons or top_n < 1 or rolling_bars < 1 or aggregate not in INTERVALS[timeframe][1]:
        raise ValueError("Select a supported focus, horizons, interval and positive window sizes.")
    if peak_at is not None and focus != "recovery":
        raise ValueError("A dated reference peak requires the recovery focus.")
    step = INTERVALS[timeframe][0] * aggregate
    if end is None:
        end = default_end(pages[0], step, fresh_collection)
    requested_start = start
    if start is None:
        duration = max(HORIZONS[n] for n in horizons) if focus in ("general", "horizons") else HORIZONS["7d"]
        start = end - max(step, duration // step * step)
    step, bars, refs = collect(pages, network, pool, token, side, timeframe, aggregate, start, end,
                               fresh_collection, extrema=focus == "general")
    scope_start = min(bars) if requested_start is None and bars else start
    expected = (end-scope_start)//step
    period = endpoint(bars, scope_start, end, step)
    scope = dict(network=network, pool=pool, token=token, side=side, currency="USD", focus=focus,
                 start=utc(scope_start), end=utc(end), planned_start=utc(start), timeframe=timeframe, aggregate=aggregate)
    metrics = {"period": period}
    coverage = candle_coverage(bars, scope_start, end, step)
    evidence = dict(dataset_id=DATASET, receipts=refs, price_points=[],
                    price_basis="Period returns use the first open and final close. Paths sample the first open and subsequent closes in USD.")
    if focus in ("general", "drawdown", "recovery"):
        evidence["price_basis"] = ("Period returns use the first open and final close. Drawdown compares scheduled "
                                   "closes. Legs and gain contributions include the first open.")
    out = dict(analysis_scope=scope, measurements=metrics, findings=[], evidence=evidence,
               coverage_and_limitations=coverage, investigation_leads=[])
    limits = coverage["limitations"]

    def observe(role, at, usd):
        if usd is not None:
            evidence["price_points"].append(dict(role=role, at=at, price_usd=usd))

    def finding(statement, metric):
        out["findings"].append(dict(statement=statement, measurement_ref="/measurements/" + metric))

    observe("period_open", period["start"], period["open_usd"])
    observe("period_close", period["end"], period["close_usd"])
    if any(ref["time_basis"] is None for ref in refs):
        limits.append("A receipt lacks an observation time. If its saved_at records the verified original live fetch, use --verified-capture-time to include its closed candles.")
    if scope_start > start:
        limits.append("The available price path starts later than the default lookback. Longer horizons retain their original boundaries.")
    net = period["return_pct"]
    if net is None:
        limits.append("A boundary price is missing for the period return.")
    else:
        finding(f"The pool's USD price changed {net:+.2f}% over the stated period.", "period")
    if focus in ("general", "horizons"):
        comparison = period_comparison(bars, start, end, step, horizons)
        metrics["holding_periods"] = comparison
        measured = [(name, p["return_pct"]) for name, p in comparison.items() if p["return_pct"] is not None]
        if len(measured) > 1:
            ordered = sorted(measured, key=lambda item: HORIZONS[item[0]])
            shortest, longest = ordered[0], ordered[-1]
            finding(f"At the same cutoff the {shortest[0]} return was {shortest[1]:+.2f}% and the {longest[0]} return was {longest[1]:+.2f}%.", "holding_periods")
            if shortest[1] > 0 > longest[1]:
                finding("The shorter window rebounded while the longer holding period still showed a loss.", "holding_periods")
            elif shortest[1] < 0 < longest[1]:
                finding("The recent pullback left the longer holding period in positive territory.", "holding_periods")
            best = max(value for _, value in ordered)
            metrics["strongest_covered_horizons"] = [name for name, value in ordered if value == best]
    if focus == "general":
        metrics["traded_range_usd"] = None
        if len(bars) == expected and all(high is not None and low is not None and high >= low
                                        and all(low <= v <= high for v in (op, cl) if v is not None)
                                        for op, cl, high, low in bars.values()):
            high = max(b[2] for b in bars.values())
            closing = period["close_usd"]
            metrics["traded_range_usd"] = dict(high=high, low=min(b[3] for b in bars.values()),
                                           closing_distance_from_high_pct=pct(closing, high) if closing else None)
        else:
            limits.append("Full-period candle highs and lows are missing or inconsistent.")
    if focus in ("return", "horizons"):
        return out
    if len(bars) != expected or any(b[1] is None for b in bars.values()):
        limits.append("Missing scheduled closes prevent measuring the complete price path.")
        return out
    closes = [(t+step, bars[t][1]) for t in sorted(bars)]
    points = [(scope_start, period["open_usd"]), *closes] if period["open_usd"] is not None else []
    if not points:
        limits.append("The opening is unavailable for full-period legs and upside contributions.")
    if peak_at is not None:
        recovery = reference_recovery(points or closes, peak_at)
        metrics["reference_recovery"] = recovery
        observe("reference_price", recovery["reference_at"], recovery["reference_usd"])
        observe("reference_trough", recovery.get("trough_at"), recovery.get("trough_usd"))
        if recovery["recovered_at"]:
            observe("recovery_close", recovery["recovered_at"], bars[epoch(recovery["recovered_at"])-step][1])
        status = recovery["status"]
        if status == "reference_unavailable":
            limits.append("The named peak has no opening or scheduled close at that timestamp within the study.")
        elif status == "no_later_observations":
            limits.append("There are no later closes from which to assess recovery of the named level.")
        elif status == "held_reference":
            finding(f"Every subsequent close held or exceeded the reference price of USD {recovery['reference_usd']:g}.", "reference_recovery")
        elif status == "recovered":
            finding(f"After trading below the named level, price first closed back at or above it at {recovery['recovered_at']}.", "reference_recovery")
        else:
            finding(f"The named level remained unrecovered. By the cutoff, prices had regained {recovery['loss_retraced_pct']:.1f}% of the fall from that level.", "reference_recovery")
        return out
    if points and focus in ("general", "persistence"):
        metrics["movement"] = movement(points)
        stats = consistency(points, rolling_bars if focus == "persistence" else None)
        metrics["consistency"] = stats
        finding(f"{stats['up']} of {expected} intervals gained. The longest uninterrupted rise lasted {stats['longest_rising_run']} intervals.", "consistency")
        if focus == "persistence" and stats["rolling"]["windows"] < 2:
            limits.append("Fewer than two rolling windows are available to compare persistence.")
        elif focus == "persistence":
            rolling = stats["rolling"]
            finding(f"Across {rolling['windows']} overlapping {rolling_bars}-bar windows, return moved from {rolling['first_pct']:+.2f}% in the first window to {rolling['latest_pct']:+.2f}% in the last.", "consistency/rolling")
    if points and focus in ("general", "persistence", "concentration"):
        gains = concentration(points, top_n)
        metrics["concentration"] = gains
        if gains["intervals"]:
            leader = gains["intervals"][0]
            share = leader["gross_upside_contribution_pct"]
            finding(f"The interval ending {leader['end']} accounted for {share:.1f}% of all upward USD price movement (Gross Upside Contribution).", "concentration/intervals/0")
            observe("largest_gain_start", leader["start"], leader["start_usd"])
            observe("largest_gain_end", leader["end"], leader["end_usd"])
            if expected > 1 and net > 0 and share > 50:
                out["investigation_leads"].append(dict(
                    start=leader["start"], end=leader["end"], finding_ref=f"/findings/{len(out['findings'])-1}",
                    question="How did swap activity during this interval compare with the other sampled intervals in this pool?",
                    required_evidence="Timestamped swaps, trade counts and USD volume for the same pool."))
            if focus == "concentration":
                if top_n > 1:
                    finding(f"The {len(gains['intervals'])} leading positive intervals together had {gains['top_n_gross_upside_contribution_pct']:.1f}% Gross Upside Contribution.", "concentration")
                if gains["after_largest_gain"]:
                    retained = gains["after_largest_gain"]["ending_change_pct"]
                    finding(f"The final close was {retained:+.2f}% relative to the close of that largest upward interval.", "concentration/after_largest_gain")
                else:
                    limits.append("The largest upward interval ended at the cutoff. There are no subsequent closes to assess retention.")
        else:
            finding("There were no positive intervals to rank.", "concentration")
    if focus in ("general", "drawdown", "recovery"):
        if len(closes) < 2:
            limits.append("A close-to-close drawdown requires at least two scheduled closes.")
            return out
        risk = downside(closes)
        metrics["downside"] = risk
        observe("drawdown_peak", risk["peak_at"], risk["peak_usd"])
        observe("drawdown_trough", risk["trough_at"], risk["trough_usd"])
        if risk["recovered_at"]:
            observe("recovery_close", risk["recovered_at"], bars[epoch(risk["recovered_at"])-step][1])
        if risk["recovery_status"] == "no_drawdown":
            finding("Every sampled price held or exceeded the preceding peak.", "downside")
        else:
            sentence = f"The deepest sampled decline was {risk['max_drawdown_pct']:.2f}% from {risk['peak_at']} to {risk['trough_at']}."
            if risk["recovered_at"]:
                sentence += f" Price regained that peak at {risk['recovered_at']}."
            else:
                sentence += f" By the cutoff price had retraced {risk['loss_retraced_pct']:.1f}% of that loss and the peak remained unrecovered."
            finding(sentence, "downside")
    return out


def candle_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("primary")
    parser.add_argument("--network", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--side", choices=("base", "quote"), required=True)
    parser.add_argument("--timeframe", choices=tuple(INTERVALS), default="hour")
    parser.add_argument("--aggregate", type=int, default=1)
    parser.add_argument("--start", type=epoch)
    parser.add_argument("--end", type=epoch)
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--verified-capture-time", "--fresh-collection", dest="fresh_collection", action="store_true",
                        help="Use saved_at for receipts whose original live capture time is verified, including replays.")
    return parser


def read_pages(args):
    pages = [read_input(args.primary, dataset=DATASET)]
    pages.extend(read_input(p, data_directory(args.primary), DATASET) for p in args.page)
    return pages


def run_method(parser, calculate):
    args = parser.parse_args()
    pages = read_pages(args)
    unit, allowed = INTERVALS[args.timeframe]
    if args.aggregate not in allowed:
        parser.error("Unsupported aggregation for this timeframe.")
    args.step = unit * args.aggregate
    if args.end is None:
        args.end = default_end(pages[0], args.step, args.fresh_collection)
    if args.start is None:
        floor = args.end - HORIZONS["7d"]
        available = (r["timestamp"] for p in pages for r in p["result"]["candles"]
                     if floor <= r["timestamp"] < args.end)
        args.start = min(available, default=floor)
    if args.start >= args.end or args.start % args.step or args.end % args.step:
        parser.error("Use an ordered UTC window aligned to the candle interval.")
    print(json.dumps(calculate(args, pages), allow_nan=False))


def study(args, pages, method, history_start, *, extrema=False, volume=False):
    step, bars, receipts = collect(pages, args.network, args.pool, args.token, args.side,
                                   args.timeframe, args.aggregate, history_start, args.end,
                                   args.fresh_collection, extrema=extrema, volume=volume)
    current = {t: row for t, row in bars.items() if t >= args.start}
    scope = dict(method=method, network=args.network, pool=args.pool, token=args.token,
                 side=args.side, currency="USD", start=utc(args.start), end=utc(args.end),
                 timeframe=args.timeframe, aggregate=args.aggregate)
    report = dict(analysis_scope=scope, measurements={}, findings=[],
                  evidence=dict(dataset_id=DATASET, receipts=receipts),
                  coverage_and_limitations=candle_coverage(current, args.start, args.end, step),
                  investigation_leads=[])
    return bars, current, report


if __name__ == "__main__":
    parser = candle_parser(__doc__)
    parser.add_argument("--focus", choices=FOCUSES, default="general")
    parser.add_argument("--peak-at", type=epoch, help="UTC opening or closing time of a named reference price for recovery.")
    parser.add_argument("--horizons", nargs="+", choices=tuple(HORIZONS), default=DEFAULT_HORIZONS)
    parser.add_argument("--rolling-bars", type=int, default=3)
    parser.add_argument("--top-n", type=int, default=1)
    args = parser.parse_args()
    pages = read_pages(args)
    result = review(pages, args.network, args.pool, args.token, args.side, args.timeframe, args.aggregate,
                    args.start, args.end, args.fresh_collection, args.focus, args.horizons, args.rolling_bars,
                    args.top_n, args.peak_at)
    print(json.dumps(result, allow_nan=False))

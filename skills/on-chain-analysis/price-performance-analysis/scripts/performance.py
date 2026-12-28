"""Measure a specified token's USD price performance from closed candles of one verified pool."""
import argparse
import json
import math
import re
from datetime import datetime, timezone

from skill_inputs import data_directory, read_input


DATASET = "onchain:charts:pool_ohlcv"
INTERVALS = {"minute": (60, (1, 5, 15)), "hour": (3600, (1, 4, 12)), "day": (86400, (1,))}


def epoch(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.utcoffset() is None or stamp.microsecond:
        raise ValueError("Supply UTC boundaries to whole seconds with a time zone.")
    return int(stamp.timestamp())


def utc(second):
    return datetime.fromtimestamp(second, timezone.utc).isoformat().replace("+00:00", "Z")


def address(value):
    if isinstance(value, str) and re.fullmatch(r"0[xX][0-9a-fA-F]{40}", value):
        return value.lower()
    return value


def check_subject(doc, network, pool, token, side, timeframe, aggregate, *, include_empty_intervals=False):
    params = doc["params"]
    if (params.get("network") != network or address(params.get("pool_address")) != address(pool)
            or params.get("currency", "usd") != "usd" or params.get("timeframe") != timeframe
            or int(params.get("aggregate", 1)) != aggregate):
        raise ValueError("Candle receipt differs from the requested network, pool, currency or interval.")
    selector = params.get("token", "base")
    exact = address(selector) == address(token)
    if not exact and selector != side:
        raise ValueError("Candle denomination differs from the requested token side.")
    context = doc["result"].get("context") or []
    # The chart puts the priced token first even when the pool's quote side was requested.
    if any(address((row.get("quote") or {}).get("address")) == address(token) for row in context):
        raise ValueError("Chart prices belong to the other pool token.")
    members = {address(row["base"]["address"]) for row in context
               if (row.get("base") or {}).get("address")}
    if (members and members != {address(token)}) or (not exact and not members):
        raise ValueError("Pool context does not verify this token on the requested side.")
    if params.get("include_empty_intervals", False) is not include_empty_intervals:
        raise ValueError("The receipt uses a different empty-interval policy.")


def price(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
        return value
    return None


def pct(current, baseline):
    return 100 * (current / baseline - 1)


def path_metrics(points):
    peak_time, peak = points[0]
    drawdown = 0.0
    episode = None
    for stamp, value in points[1:]:
        if value > peak:
            peak_time, peak = stamp, value
        decline = pct(value, peak)
        if decline < drawdown:
            drawdown = decline
            episode = (peak_time, peak, stamp)
    if episode is None:
        return dict(max_drawdown_pct=0.0, peak_at=None, trough_at=None, recovered_at=None)
    peak_time, peak, trough = episode
    recovery = next((utc(t) for t, val in points if t > trough and val >= peak), None)
    return dict(max_drawdown_pct=drawdown, peak_at=utc(peak_time), trough_at=utc(trough), recovered_at=recovery)


def collect(pages, network, pool, token, side, timeframe, aggregate, start, end, fresh_collection=False,
            extrema=False, volume=False):
    unit, allowed = INTERVALS[timeframe]
    step = unit * aggregate
    if aggregate not in allowed or end <= start or start % step or end % step:
        raise ValueError("Use an allowed aggregate and ordered interval-aligned UTC boundaries.")
    bars = {}
    refs = []
    for doc in pages:
        check_subject(doc, network, pool, token, side, timeframe, aggregate)
        observed = doc.get("observed_at") or doc.get("queried_at")
        basis = "source" if observed else None
        if not observed and fresh_collection and doc.get("saved_at"):
            observed, basis = doc["saved_at"], "live_receipt_capture"
        capture = datetime.fromisoformat(observed.replace("Z", "+00:00")) if observed else None
        if capture is not None and capture.utcoffset() is None:
            capture = None
        refs.append(dict(result_id=doc.get("result_id"), params=doc["params"], observed_at=observed, time_basis=basis))
        for row in doc["result"]["candles"]:
            t = row["timestamp"]
            if not start <= t < end:
                continue
            if t % step:
                raise ValueError("Candle opening is misaligned with the requested interval.")
            if capture is None or t + step > capture.timestamp():
                continue
            values = (price(row.get("open")), price(row.get("close")))
            if extrema:
                values += (price(row.get("high")), price(row.get("low")))
            if volume:
                amount = row.get("volume")
                valid = type(amount) in (int, float) and math.isfinite(amount) and amount >= 0
                values += (amount if valid else None,)
            if t in bars and values != bars[t]:
                raise ValueError("Overlapping pages disagree on candle measurements.")
            bars[t] = values
    return step, bars, refs


def analyze(pages, network, pool, token, side, timeframe, aggregate, start, end, fresh_collection=False):
    step, bars, refs = collect(pages, network, pool, token, side, timeframe, aggregate, start, end, fresh_collection)
    expected = (end - start) // step
    opening = bars.get(start, (None, None))[0]
    closing = bars.get(end-step, (None, None))[1]
    valid_closes = sum(close is not None for _, close in bars.values())
    full_path = valid_closes == expected and expected >= 2
    metrics = dict(open_usd=opening, close_usd=closing, period_return_pct=None,
                   max_drawdown_pct=None, peak_at=None, trough_at=None, recovered_at=None)
    if opening is not None and closing is not None:
        metrics["period_return_pct"] = pct(closing, opening)
    if full_path:
        points = [(t+step, bars[t][1]) for t in sorted(bars)]
        metrics.update(path_metrics(points))
    limits = []
    if opening is None or closing is None:
        limits.append("A boundary price is missing. The requested period return is unavailable.")
    if not full_path:
        limits.append("Drawdown and recovery require all scheduled closes and at least two observations.")
    return dict(scope=dict(network=network, pool=pool, token=token, side=side, currency="USD",
                           start=utc(start), end=utc(end), timeframe=timeframe, aggregate=aggregate),
                baseline="First candle open for return. Scheduled closes for drawdown.",
                measurements=metrics, coverage=dict(expected_bars=expected, closed_bars=len(bars),
                valid_closes=valid_closes, complete_path=full_path), evidence=refs, limitations=limits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--network", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--side", choices=("base", "quote"), required=True)
    parser.add_argument("--timeframe", choices=tuple(INTERVALS), required=True)
    parser.add_argument("--aggregate", type=int, default=1)
    parser.add_argument("--start", type=epoch, required=True)
    parser.add_argument("--end", type=epoch, required=True)
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--fresh-collection", action="store_true")
    args = parser.parse_args()
    pages = [read_input(args.primary, dataset=DATASET)]
    pages.extend(read_input(p, data_directory(args.primary), DATASET) for p in args.page)
    print(json.dumps(analyze(pages, args.network, args.pool, args.token, args.side, args.timeframe,
                             args.aggregate, args.start, args.end, args.fresh_collection), allow_nan=False))

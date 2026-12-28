"""Compare USD turnover in two closed, equal-length windows of one verified DEX pool."""
import argparse
import json
import math
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from statistics import median

from performance import address, check_subject
from skill_inputs import canonical_dataset_id, data_directory, read_input

DATASET = "onchain:charts:pool_ohlcv"
VERSION = "2.0.0"
INTERVALS = {"second": (1, (1, 15, 30)), "minute": (60, (1, 5, 15)),
             "hour": (3600, (1, 4, 12)), "day": (86400, (1,))}
ZERO = Decimal(0)


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def stamp(value, *, boundary=False):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() is None or (boundary and t.microsecond):
        raise ValueError("Supply dated UTC instants and whole-second window boundaries.")
    return int(t.timestamp())


def share(value, total):
    return 100 * value / total if total else None


def settings(scope):
    if scope.get("side") not in ("base", "quote") or not all(isinstance(scope.get(k), str)
            and scope[k].strip() for k in ("network", "pool", "token")):
        raise ValueError("Supply network, full pool and token addresses, and base or quote side.")
    tf, agg = scope.get("timeframe", "hour"), scope.get("aggregate", 1)
    if tf not in INTERVALS or type(agg) is not int or agg not in INTERVALS[tf][1]:
        raise ValueError("Unsupported native interval or aggregate.")
    step = INTERVALS[tf][0] * agg
    start, end = (stamp(v, boundary=True) for v in scope["target"])
    ref_start, ref_end = ((stamp(v, boundary=True) for v in scope["reference"])
                          if "reference" in scope else (start - (end-start), start))
    if (end <= start or ref_end > start or ref_end-ref_start != end-start
            or any(t % step for t in (ref_start,ref_end,start,end))):
        raise ValueError("Use aligned, equal, non-overlapping windows with the reference first.")
    return tf, agg, step, (ref_start, ref_end), (start, end)


def turnover(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    number = Decimal(str(value))
    return number if number.is_finite() and number >= 0 else None


def read_bars(docs, scope, tf, agg, step, windows, verified_capture):
    bars, issues, evidence = {}, {}, []
    for index, doc in enumerate(docs):
        p = doc["params"]
        if canonical_dataset_id(doc["dataset_id"]) != DATASET or doc.get("dataset_version") != VERSION:
            raise ValueError("Use a fixed-pool OHLCV 2.0.0 receipt for every page.")
        check_subject(doc, scope["network"], scope["pool"], scope["token"], scope["side"], tf, agg,
                      include_empty_intervals=scope.get("include_empty_intervals", False))
        observed = doc.get("observed_at") or doc.get("queried_at")
        basis = "source_observation" if observed else None
        if not observed and verified_capture and doc.get("saved_at"):
            observed, basis = doc["saved_at"], "verified_original_capture"
        cutoff = stamp(observed) if observed else None
        evidence.append(dict(receipt=doc.get("result_id") or f"inline-page-{index+1}",
                             dataset=DATASET, version=VERSION, params=p, observed_at=observed, time_basis=basis))
        for row in doc["result"]["candles"]:
            opening = row["timestamp"]
            if type(opening) is not int or opening % step:
                raise ValueError("Expected a grid-aligned Unix opening in seconds.")
            if not any(lo <= opening < hi for lo, hi in windows):
                continue
            if cutoff is None or opening+step > cutoff:
                if opening not in bars:
                    issues[opening] = "unverified_close"
                continue
            if "before_timestamp" in p and opening > p["before_timestamp"]:
                raise ValueError("Returned opening is later than the receipt's request boundary.")
            value = turnover(row.get("volume"))
            if opening in bars and bars[opening] != value:
                issues[opening] = "conflicting_pages"
                bars[opening] = None
            elif opening not in bars:
                bars[opening] = value
                if value is None:
                    issues[opening] = ("missing_volume_field" if "volume" not in row else
                                       "null_volume" if row["volume"] is None else "invalid_volume")
                else:
                    issues.pop(opening, None)
    return bars, issues, evidence


def block(bounds, step, bars, issues, missing_reason):
    lo, hi = bounds
    expected = (hi-lo)//step
    amounts = {t: v for t, v in bars.items() if lo <= t < hi and v is not None}
    complete = len(amounts) == expected
    observed = sum(amounts.values(), ZERO) if amounts else None
    excluded = Counter(reason for t, reason in issues.items() if lo <= t < hi)
    missing = expected-len(amounts)-sum(excluded.values())
    if missing:
        excluded[missing_reason] = missing
    metrics = dict(start=utc(lo), end=utc(hi), total_usd=observed if complete else None,
                   observed_sum_usd=observed, median_observed_bar_usd=median(amounts.values()) if amounts else None)
    gaps = []
    cursor = lo
    for opening in sorted(amounts):
        if opening > cursor:
            gaps.append([utc(cursor), utc(opening)])
        cursor = opening+step
    if cursor < hi:
        gaps.append([utc(cursor), utc(hi)])
    coverage = dict(expected_bars=expected, usable_bars=len(amounts), complete=complete,
                    excluded=dict(excluded), unavailable_ranges=gaps)
    return amounts, metrics, coverage


def runs_above(values, step, threshold):
    runs = []
    for t, value in sorted(values.items()):
        if value > threshold:
            if runs and runs[-1][1] == t:
                runs[-1][1] += step
            else:
                runs.append([t, t+step])
    return [dict(start=utc(lo), end=utc(hi), bars=(hi-lo)//step) for lo, hi in runs]


def analyze(scope, docs, *, verified_capture=False, errors=(), top_k=1, multiple=1):
    if not docs and not errors:
        raise ValueError("Supply an OHLCV receipt or the actual source error.")
    if type(top_k) is not int or top_k < 1 or not math.isfinite(multiple) or multiple <= 0:
        raise ValueError("Use a positive top-k and a positive finite reference multiple.")
    tf, agg, step, reference, target = settings(scope)
    bars, issues, evidence = read_bars(docs, scope, tf, agg, step, (reference,target), verified_capture)
    missing_reason = "absent_opening"
    if errors:
        missing_reason = "unobserved_with_source_error" if docs else "failed_request_no_receipt"
    r, ref, rc = block(reference, step, bars, issues, missing_reason)
    t, event, tc = block(target, step, bars, issues, missing_reason)
    complete = rc["complete"] and tc["complete"]
    delta = event["total_usd"]-ref["total_usd"] if complete else None
    comparison = dict(change_usd=delta, change_pct=share(delta, ref["total_usd"]) if complete else None,
                      gross_positive_increment_usd=None, top_positive_increments=None,
                      gross_decrease_usd=None, top_decreases=None)
    offset = target[0]-reference[0]
    # Equal ordinal positions compare the first bar with the first, and so on.
    rows = []
    for opening in sorted(set(t) | {k+offset for k in r} | {k for k in issues if target[0] <= k < target[1]}):
        a, b = r.get(opening-offset), t.get(opening)
        rows.append(dict(reference_start=utc(opening-offset), target_start=utc(opening),
                         reference_usd=a, target_usd=b, change_usd=b-a if a is not None and b is not None else None,
                         target_turnover_share_pct=share(b,event["total_usd"]) if tc["complete"] and b is not None else None))
    if complete:
        positive = sorted((row for row in rows if row["change_usd"] > 0),
                          key=lambda row: (-row["change_usd"],row["target_start"]))
        declines = sorted((row for row in rows if row["change_usd"] < 0),
                          key=lambda row: (row["change_usd"],row["target_start"]))
        gross = sum((row["change_usd"] for row in positive), ZERO)
        decrease = sum((-row["change_usd"] for row in declines), ZERO)
        for row in rows:
            row["positive_increment_share_pct"] = share(max(ZERO,row["change_usd"]),gross)
            row["gross_decrease_share_pct"] = share(max(ZERO,-row["change_usd"]),decrease)
            row["signed_net_change_share_pct"] = share(row["change_usd"],delta)
        comparison.update(gross_positive_increment_usd=gross, top_positive_increments=positive[:top_k],
                          gross_decrease_usd=decrease, top_decreases=declines[:top_k])
    threshold = ref["median_observed_bar_usd"] * Decimal(str(multiple)) if rc["complete"] else None
    for row in rows:
        baseline = ref["median_observed_bar_usd"] if rc["complete"] else None
        row["reference_median_multiple"] = row["target_usd"]/baseline if baseline and row["target_usd"] is not None else None
    persistence = dict(reference_median_usd=ref["median_observed_bar_usd"] if rc["complete"] else None,
                       multiple=multiple, threshold_usd=threshold,
                       observed_runs=runs_above(t,step,threshold) if threshold is not None else None,
                       target_complete=tc["complete"])
    ranked = sorted((row for row in rows if row["target_usd"] is not None),
                    key=lambda row: (-row["target_usd"],row["target_start"]))
    measurements = dict(reference=ref, target=event, comparison=comparison, paired_bars=rows,
                        top_turnover_bars=ranked[:top_k] if tc["complete"] else None,
                        top_k_target_turnover_share_pct=share(sum((r["target_usd"] for r in ranked[:top_k]), ZERO),
                                                             event["total_usd"]) if tc["complete"] else None,
                        persistence=persistence, token_quantity=None, implied_usd_per_token=None)
    findings = []
    if complete:
        direction = "increased" if delta>0 else "decreased" if delta<0 else "was unchanged"
        findings.append(dict(statement=f"Pool turnover {direction}, from ${ref['total_usd']:,.2f} to ${event['total_usd']:,.2f}.",
                             measurement_ref="/measurements/comparison"))
        leaders = comparison["top_positive_increments"]
        if delta < 0:
            first = comparison["top_decreases"][0]
            findings.append(dict(statement=f"The bar opening at {first['target_start']} traded "
                                 f"${-first['change_usd']:,.2f} less than its matched reference bar, "
                                 f"{first['gross_decrease_share_pct']:.2f}% of gross decreases.",
                                 measurement_ref="/measurements/comparison/top_decreases/0"))
        elif leaders:
            first = leaders[0]
            findings.append(dict(statement=f"The bar opening at {first['target_start']} added ${first['change_usd']:,.2f} "
                                 f"over its matched reference bar, {first['positive_increment_share_pct']:.2f}% of positive increments.",
                                 measurement_ref="/measurements/comparison/top_positive_increments/0"))
    else:
        findings.append(dict(statement="Full-window change is unresolved. The observed amounts and missing-bar counts show the usable coverage.",
                             measurement_ref="/measurements/comparison"))
    return dict(analysis_scope=dict(scope, timeframe=tf, aggregate=agg, reference=[utc(x) for x in reference],
                                    target=[utc(x) for x in target], market_scope="specified pool", unit="USD"),
                measurements=measurements, findings=findings, evidence=dict(pages=evidence),
                coverage_and_limitations=dict(reference=rc, target=tc, source_errors=list(errors),
                    quantity_basis="The fixed-pool contract supplies USD turnover only for this request."),
                investigation_leads=[])


def add_peer(report, scope, market, pages, verified_capture, errors=()):
    """Keep the subject's result usable when the requested comparison is unsupported."""
    outcome = dict(market=market, status="unavailable", target_minus_peer_pp=None,
                   receipt_ids=[p.get("result_id") or f"inline-peer-{i+1}" for i, p in enumerate(pages)])
    report["measurements"]["named_peer"] = outcome
    try:
        if set(market) != {"pool", "token", "side"} or address(market["token"]) == address(scope["token"]):
            raise ValueError("Supply a distinct named peer token and its verified pool and side on the same network.")
        peer = analyze(dict(scope, **market), pages, verified_capture=verified_capture, errors=errors)
    except (ValueError, KeyError, TypeError) as exc:
        outcome["reason"] = str(exc)
        return
    report["evidence"]["peer_pages"] = peer["evidence"]["pages"]
    report["coverage_and_limitations"]["named_peer"] = peer["coverage_and_limitations"]
    m = peer["measurements"]
    a = report["measurements"]["comparison"]["change_pct"]
    b = m["comparison"]["change_pct"]
    outcome.update(reference_usd=m["reference"]["total_usd"], target_usd=m["target"]["total_usd"], peer_change_pct=b)
    if a is not None and b is not None:
        outcome.update(status="measured", target_minus_peer_pp=a-b)
    else:
        outcome["reason"] = "Both growth rates need complete windows and positive reference turnover."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", nargs="?")
    parser.add_argument("--scope", required=True, type=json.loads)
    parser.add_argument("--page", action="append", default=[])
    parser.add_argument("--verified-capture-time", action="store_true")
    parser.add_argument("--error", action="append", default=[])
    parser.add_argument("--top-k", type=int, default=1)
    parser.add_argument("--baseline-multiple", type=float, default=1)
    parser.add_argument("--peer", help="Primary receipt ID or inline result for a named same-chain peer.")
    parser.add_argument("--peer-market", type=json.loads)
    parser.add_argument("--peer-page", action="append", default=[])
    parser.add_argument("--peer-error", action="append", default=[], help="Actual failure retrieving the named peer.")
    args = parser.parse_args()
    if args.page and not args.receipt:
        parser.error("A secondary page requires a primary receipt.")
    peer_requested = bool(args.peer or args.peer_market or args.peer_page or args.peer_error)
    if peer_requested and (not args.peer_market or not (args.peer or args.peer_error) or (args.peer_page and not args.peer)):
        parser.error("A peer comparison requires --peer-market and a peer receipt or its lookup error.")
    if args.peer and not args.receipt:
        parser.error("Use the primary market receipt to locate the additional peer receipts.")
    docs = []
    if args.receipt:
        docs = [read_input(args.receipt, dataset=DATASET)]
        docs.extend(read_input(p, data_directory(args.receipt), DATASET) for p in args.page)
    report = analyze(args.scope,docs,verified_capture=args.verified_capture_time,errors=args.error,
                     top_k=args.top_k,multiple=args.baseline_multiple)
    if peer_requested:
        pages = []
        if args.peer:
            try:
                for page in [args.peer, *args.peer_page]:
                    pages.append(read_input(page, data_directory(args.receipt)))
            except (OSError, ValueError, KeyError) as exc:
                args.peer_error.append(str(exc))
        add_peer(report, args.scope, args.peer_market, pages, args.verified_capture_time, args.peer_error)
    print(json.dumps(report, default=float, allow_nan=False))


if __name__ == "__main__":
    main()

"""Source-independent ranking and anomaly rules for on-chain pool and meme token observations."""
from collections import Counter
from decimal import Decimal, InvalidOperation

MINUTES = {"m5": 5, "m30": 30, "h1": 60, "h6": 360, "h24": 1440}
ENCLOSING_WINDOW = {"m5": "m30", "h1": "h6", "h6": "h24", "h24": "h48"}


def number(value, minimum=0):
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        return None
    return result if result.is_finite() and result >= minimum else None


def scale_ranks(identities, values, percent=30):
    by_pool = {}
    for key, value in zip(identities, values):
        if key is not None:
            by_pool[key] = value if key not in by_pool or by_pool[key] == value else None

    counts = Counter(value for value in by_pool.values() if value is not None)
    eligible = sum(counts.values())
    ranks = {}
    last = 0
    for value in sorted(counts, reverse=True):
        first = last + 1
        last += counts[value]
        band = f"top{percent}" if value > 0 and last * 100 <= percent * eligible else "outside"
        ranks[value] = {"rank": first, "tie_end": last, "eligible": eligible, "band": band}
    unavailable = {"rank": None, "tie_end": None, "eligible": eligible, "band": "unavailable"}
    return [ranks.get(by_pool.get(key), unavailable) for key in identities]


def rank_cohort(keys, rows):
    for metric, rank_name in (("volume", "volume_rank"), ("ratio", "turnover_rank")):
        ranks = scale_ranks(keys, [row[metric] for row in rows], percent=20)
        for row, rank in zip(rows, ranks):
            row[rank_name] = rank


def turnover(row):
    volume, turnover = row["volume_rank"], row["turnover_rank"]
    if volume["rank"] is None or turnover["rank"] is None:
        return "missing_volume_or_cap", None
    if volume["band"] == turnover["band"] == "top20":
        source = row["valuation_source"]
        return "hit", {"volume_usd": float(row["volume"]), "valuation_source": source, source: float(row["valuation"]),
                       "volume_to_cap": float(row["ratio"]),
                       "volume_rank": [volume["rank"], volume["eligible"]],
                       "turnover_rank": [turnover["rank"], turnover["eligible"]]}
    return "below_threshold", None


def acceleration(row):
    w = row["field"]
    current = row["volume"]
    minutes = MINUTES[w]
    source = row.get("prior_day") if w == "h24" else None
    if w == "h24":
        if source is None:
            return "missing_baseline", None
        previous = source["volume"]
        prior_minutes = minutes
    else:
        enclosing = ENCLOSING_WINDOW[w]
        long_total = number(row["volumes"].get(enclosing))
        if long_total is None:
            return "missing_baseline", None
        prior_minutes = min(MINUTES[enclosing], row["age_minutes"]) - minutes
        if prior_minutes <= 0:
            return "insufficient_history", None
        if current is None or long_total < current:
            return "missing_or_inconsistent_volume", None
        previous = long_total - current
    if current is None or row["change"] is None:
        return "missing_volume_or_return", None
    if previous == 0:
        return "zero_baseline", None
    # Cross multiplication keeps the inclusive 3x boundary independent of division rounding.
    if row["change"] > 0 and current * prior_minutes >= 3 * previous * minutes:
        baseline = previous * minutes / prior_minutes
        return "hit", {"volume_usd": float(current), "prior_minutes": float(prior_minutes),
                       "prior_mean_usd": float(baseline), "volume_multiple": float(current / baseline),
                       "return_pct": float(row["change"]),
                       **({k: v for k, v in source.items() if k != "volume"} if source else {})}
    return "below_threshold", None


def cap_move(row):
    cap, change = row["valuation"], row["change"]
    if cap is None or change is None:
        return "missing_cap_or_return", None
    if cap < 10_000_000:
        return "outside_cap_tiers", None
    short = row["window"] in ("5m", "1h")
    if cap >= 100_000_000:
        threshold = 5 if short else 10
        magnitude = abs(change)
    else:
        threshold = 10 if short else 20
        magnitude = change
    if magnitude > threshold:
        source = row["valuation_source"]
        return "hit", {"valuation_source": source, source: float(cap), "return_pct": float(change), "threshold_pct": threshold}
    return "below_threshold", None

"""Test whether rising reported open interest and a funding sign coincide across venues."""
import argparse
from decimal import Decimal
import json

from skill_inputs import data_directory
from venue import VENUES, read_page


def coverage(rows, sign):
    valid = [r for r in rows if r["current"]["rate"] is not None]
    rising = [r for r in valid if r["oi_change"] > 0]
    joint = [r for r in rising if sign * r["current"]["rate"] > 0]
    n = len(valid)
    venues = sorted({r["exchange_id"] for r in valid})
    return dict(matched_oi=len(rows), valid_funding=n, missing_funding=len(rows) - n,
                venues=venues, oi_rising_with_rate=len(rising), joint=len(joint),
                joint_pct=100 * len(joint) / n if n else None,
                majority=2 * len(joint) > n if n >= 2 and len(venues) >= 2 else None,
                joint_index_rising=sum(r["index_change_pct"] is not None and r["index_change_pct"] > 0
                                       for r in joint),
                joint_index_unknown=sum(r["index_change_pct"] is None for r in joint))


def compare(args):
    if args.age_s <= 0:
        raise ValueError("Expected a positive trade age in seconds")
    new, end, query = read_page(args.receipt, args.coin, args.age_s)
    old, start, prior_query = read_page(args.previous, args.coin, args.age_s, data_directory(args.receipt))
    if not end["version"] or start["version"] != end["version"]:
        raise ValueError("Use two receipts from one dataset version")
    if query != prior_query or start["retrieved_s"] >= end["retrieved_s"]:
        raise ValueError("Use chronologically ordered snapshots with matching parameters")
    matched, excluded = [], []
    for key in sorted(set(new) | set(old)):
        venue, symbol = key
        previous, current = old.get(key), new.get(key)
        if previous is None or current is None:
            reason = "current_only" if previous is None else "prior_only"
        elif current["trade_s"] <= previous["trade_s"]:
            reason = "trade_clock_did_not_advance"
        elif current["index_id"] != previous["index_id"] or not current["index_id"]:
            reason = "index_identity_unconfirmed"
        else:
            index_change = None
            if previous["index"] and current["index"]:
                index_change = 100 * (current["index"] / previous["index"] - 1)
            change = Decimal(str(current["oi"])) - Decimal(str(previous["oi"]))
            matched.append(dict(exchange_id=venue, symbol=symbol, previous=previous, current=current,
                                oi_change=float(change), index_change_pct=index_change))
            continue
        excluded.append(dict(exchange_id=venue, symbol=symbol, reason=reason))
    sign = 1 if args.sign == "positive" else -1
    base = coverage(matched, sign)
    drop = {v: coverage([r for r in matched if r["exchange_id"] != v], sign) for v in base["venues"]}
    robust = None
    if len(drop) == len(VENUES) and all(d["majority"] is not None for d in drop.values()):
        robust = base["majority"] and all(d["majority"] for d in drop.values())
    return dict(coin_id=args.coin, funding_sign=args.sign, max_trade_age_s=args.age_s, previous=start,
                current=end, elapsed_s=round(end["retrieved_s"] - start["retrieved_s"], 6), contracts=matched,
                unmatched=excluded, summary=base, excluding_venue=drop, majority_survives_all_exclusions=robust)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt")
    parser.add_argument("--previous", required=True, metavar="EARLIER_RESULT_ID")
    parser.add_argument("--coin", required=True)
    parser.add_argument("--age-s", type=int, default=300)
    parser.add_argument("--sign", choices=["positive", "negative"], default="positive")
    return compare(parser.parse_args())


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except (ArithmeticError, ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Check both saved pages, identifiers and dates"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        raise SystemExit(2) from None

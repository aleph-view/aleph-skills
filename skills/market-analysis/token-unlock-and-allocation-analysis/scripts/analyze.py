"""Size one documented token release against a dated circulating supply snapshot."""
import argparse
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_EVEN, localcontext
import json
import math
import re
from urllib.parse import urlsplit

from skill_inputs import read_input


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def text(value, field, limit=240):
    require(isinstance(value, str) and 0 < len(value) <= limit and value.isprintable()
            and value == value.strip() and value.casefold() not in ("unknown", "none", "n/a", "tbd"),
            "Invalid or missing " + field)
    return value


def exact_day(value):
    day = date.fromisoformat(value)
    require(day.isoformat() == value, "Use a calendar date in YYYY-MM-DD format")
    return day


def utc(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(stamp.utcoffset() is not None, "Use a timestamp with an explicit time zone")
    return stamp.astimezone(timezone.utc)


def distinct_fields(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate notice field")
        result[key] = value
    return result


def verify_reference(url, host):
    text(url, "notice reference", 600)
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.netloc == host and parsed.path.startswith("/")
            and parsed.path.strip("/") and not parsed.query and not any(c.isspace() for c in url)
            and "\\" not in url, "Supply a public HTTPS page on the independently checked host")


def check_amount(notice, symbol):
    raw = notice["amount_tokens"]
    require(isinstance(raw, str) and re.fullmatch(r"[0-9]{1,48}(?:\.[0-9]{1,36})?", raw)
            and Decimal(raw) > 0, "Supply a positive token quantity as plain decimal text")
    excerpt = text(notice["passage"], "notice passage", 500)
    require(re.search(r"\b(?:unlock|vest|releas|distribut)\w*\b", excerpt, re.I),
            "Quote the release wording together with the amount")
    require(not re.search(r"\b(about|around|roughly|estimated?|approx\w*|at least|minimum|between|less than|"
                          r"more than|potentially|projected|target)\b|[~<>]",
                          excerpt.casefold().replace("no more than", "at most")),
            "An estimate or range cannot establish a release size")
    cap = re.search(r"\b(up to|at most|no more than|capped at|maximum(?: of)?|not exceed(?:ing)?)\b",
                    excerpt, re.I)
    require(notice["kind"] == ("upper_bound" if cap else "fixed"),
            "The declared amount type conflicts with the notice wording")
    scale = {"": 0, "thousand": 3, "million": 6, "billion": 9, "trillion": 12}
    pattern = (r"(?<![\w.,+%$-])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(\.\d+)?"
               r"(?:\s+(thousand|million|billion|trillion))?\s+(?:tokens?|" + re.escape(symbol) + r")\b")
    matches = re.findall(pattern, excerpt, re.I)
    require(len(matches) == 1, "Quote one unambiguous token quantity with its unit")
    whole, fraction, magnitude = matches[0]
    stated = Decimal(whole.replace(",", "") + fraction).scaleb(scale[magnitude.lower()])
    require(stated == Decimal(raw), "Token amount differs from the notice passage")
    return stated


def check_calendar(notice, checked):
    event = exact_day(notice["event_date"])
    require(event > checked, "Use a future calendar date after the review day")
    if notice["calendar"] == "single":
        require("first" not in notice and "last" not in notice, "Conflicting schedule types")
        require(not re.search(r"\b(monthly|each month|every month)\b", notice["passage"], re.I),
                "A recurring release requires a calendar rule")
        month = event.strftime("%B")
        stated = (rf"\b(?:{event.isoformat()}|{month} 0?{event.day},? {event.year}|"
                  rf"0?{event.day} {month} {event.year})\b")
        require(re.search(stated, notice["passage"], re.I), "The quoted release date differs from the selected date")
    else:
        require(notice["calendar"] == "monthly", "Unsupported release calendar")
        first, last = exact_day(notice["first"]), exact_day(notice["last"])
        require(first <= event <= last and first.day == last.day == event.day <= 28,
                "Event is outside the documented monthly rule")
        day = re.search(r"\b(\d{1,2})(?:st|nd|rd|th) of (?:each|every) month\b", notice["passage"], re.I)
        require(day and int(day[1]) == event.day, "Quote the documented monthly day")
        previous = event.replace(day=1).toordinal() - 1
        prior = date.fromordinal(previous).replace(day=event.day)
        require(event == first or prior <= checked, "An earlier scheduled date exists for this group")
    return event


def check_notice(args, coin, snapshot_day):
    notice = json.loads(args.notice, object_pairs_hook=distinct_fields)
    required = {"coin_id", "symbol", "name", "network", "contract", "identity_url", "notice_url",
                "checked_on", "beneficiary", "passage", "calendar", "event_date", "kind", "amount_tokens",
                "uncertainty"}
    require(isinstance(notice, dict) and required <= set(notice) <= required | {"first", "last", "published_on"},
            "Check the required notice fields")
    require(notice["coin_id"] == coin["id"] and notice["name"] == coin["name"]
            and notice["symbol"].casefold() == coin["symbol"].casefold(), "Notice and market identity differ")
    for key in ("name", "network", "beneficiary", "uncertainty"):
        text(notice[key], key)
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9:._-]{7,159}", notice["contract"]),
            "Supply the full token contract or mint")
    if notice["contract"].startswith("0x"):
        require(re.fullmatch(r"0x(?:[a-fA-F0-9]{40}|[a-fA-F0-9]{64})", notice["contract"])
                and int(notice["contract"], 16) > 0, "Check contract format and length")
    host = args.official_host
    require(len(host) <= 253 and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host),
            "Supply the exact official hostname in lowercase")
    for key in ("identity_url", "notice_url"):
        verify_reference(notice[key], host)
    checked = exact_day(notice["checked_on"])
    require(checked == snapshot_day, "Review the schedule on the same UTC date as the snapshot")
    if "published_on" in notice:
        require(exact_day(notice["published_on"]) <= checked, "Publication follows the review date")
    check_calendar(notice, checked)
    return notice, check_amount(notice, args.symbol)


def analyze(args):
    doc = read_input(args.receipt)
    require(doc["dataset_id"].removeprefix("data:") == "market.coins.markets"
            and re.fullmatch(r"[a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", doc["result_id"] or ""),
            "Use a saved coin markets result")
    result = doc["result"]
    require(not any(part.get(k) for part in (doc, result) for k in ("partial", "error", "truncated", "has_more")),
            "Incomplete market receipt")
    rows = result["coins"]
    require(isinstance(rows, list) and type(doc["row_count"]) is int and len(rows) == doc["row_count"],
            "Missing or inconsistent market rows")
    text(args.asset, "coin ID")
    text(args.symbol, "token symbol", 40)
    # A saved page may carry default filters. Match the returned identity directly.
    matches = [row for row in rows if row["id"] == args.asset]
    require(len(matches) == 1 and matches[0]["symbol"].casefold() == args.symbol.casefold(),
            "Expected a unique matching coin ID and symbol")
    coin, = matches
    as_of = exact_day(args.as_of)
    updated, saved = utc(coin["last_updated"]), utc(doc["saved_at"])
    require(updated <= saved and updated.date() == saved.date() == as_of,
            "Supply and retrieval must match the selected UTC day in chronological order")
    supplied = coin["circulating_supply"]
    require(type(supplied) in (int, float) and math.isfinite(supplied) and supplied > 0,
            "No positive dated circulating supply")
    circulating = Decimal(str(supplied))
    with localcontext() as context:
        context.prec = 128
        notice, amount = check_notice(args, coin, as_of)
        limited = notice["kind"] == "upper_bound"
        share = 100 * amount / circulating
        places = min(-6, share.adjusted() - 5)
        pct = share.quantize(Decimal(1).scaleb(places), rounding=ROUND_CEILING if limited else ROUND_HALF_EVEN)
    return {
        "status": "scheduled_upper_bound" if limited else "scheduled_fixed",
        "coin_id": coin["id"], "symbol": coin["symbol"], "name": coin["name"],
        "circulating_tokens": format(circulating, "f"), "observed_at": coin["last_updated"],
        "market_result_id": doc["result_id"], "saved_at": doc["saved_at"],
        "scheduled_tokens": None if limited else format(amount, "f"),
        "scheduled_share_pct": None if limited else format(pct, "f"),
        "maximum_tokens": format(amount, "f") if limited else None,
        "maximum_share_pct": format(pct, "f") if limited else None,
        "rounding": "upward" if limited else "nearest, ties to even",
        "settlement": "unknown", "executed_tokens": None, "net_circulation_change": None,
        "event_time": None, "event_timezone": None, "group_split": None,
        "notice": notice, "official_host": args.official_host,
        "source_scope": "Caller-reviewed issuer record. The market receipt supplies the denominator only."
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("receipt", help="Saved coin markets file")
    parser.add_argument("--asset", required=True, help="Exact coin ID")
    parser.add_argument("--symbol", required=True, help="Token symbol")
    parser.add_argument("--as-of", required=True, help="UTC snapshot and review date")
    parser.add_argument("--official-host", required=True, help="Independently verified project hostname")
    parser.add_argument("--notice", required=True, help="Reviewed notice fields in one JSON string")
    try:
        output = analyze(parser.parse_args())
        print(json.dumps(output, allow_nan=False, sort_keys=True, separators=(",", ":")))
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, OSError) as exc:
        parser.error(str(exc))

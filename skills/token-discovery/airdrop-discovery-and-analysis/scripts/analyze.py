"""Reconcile a public airdrop lead with independently reviewed program terms."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from urllib.parse import urlsplit

from skill_inputs import data_directory, read_input


def require(condition, message):
    if not condition:
        raise ValueError(message)


def distinct_fields(items):
    obj = dict(items)
    require(len(obj) == len(items), "Conflicting notice fields")
    return obj


def instant(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.utcoffset() is not None, "Specify a time zone")
    return parsed.astimezone(timezone.utc)


def unique(rows):
    require(len(rows) == 1, "Expected one exact match")
    return rows[0]


def receipt(value, dataset, cutoff, folder=None):
    doc = read_input(value, folder, dataset)
    require(instant(doc["saved_at"]) <= cutoff, "Receipt saved after the cutoff")
    require(not any(d.get(k) for d in (doc, doc["result"]) for k in ("error", "partial", "truncated")),
            "Incomplete receipt")
    return doc


def discover(doc, program):
    rows = doc["result"]["categories"]
    require(isinstance(rows, list) and len(rows) <= 1000, "Expected a category page")
    pool = doc["result"].get("pool")
    if doc["params"].get("view") == "volume_top100":
        require(pool and pool["selected"] == len(rows) <= 100, "Category page count mismatch")
    require(doc.get("row_count", len(rows)) == len(rows), "Category receipt count mismatch")
    idx, row = unique([(i, item) for i, item in enumerate(rows) if item["id"] == program])
    require("airdrop" in row["name"].lower(), "Select an airdrop program category")
    require(instant(row["updated_at"]) <= instant(doc["saved_at"]), "Future category update")
    leads = row["top_3_coins_id"]
    require(isinstance(leads, list) and 0 < len(leads) <= 3 and
            all(isinstance(s, str) and s.strip() for s in leads) and len(set(leads)) == len(leads),
            "Missing or ambiguous token leads")
    return dict(program=program, category=row["name"], category_index=idx,
                receipt=doc["result_id"], saved_at=doc["saved_at"], updated_at=row["updated_at"],
                category_rows=len(rows), leads=leads, status="leads_only", personal_eligibility=None,
                claim_deadline=None, actual_distribution=None)


def identity(doc, report, coin, symbol):
    require(coin in report["leads"], "The project is absent from the selected program leads")
    require(doc["params"].get("id") and doc["params"].get("include_tickers") == "unexpired",
            "Expected a venue and unexpired ticker selection")
    rows = doc["result"]["tickers"]
    require(isinstance(rows, list) and len(doc["result"]["exchanges"]) == 1, "Expected one venue")
    matches = [(i, row) for i, row in enumerate(rows) if row.get("coin_id") == coin or row.get("base") == symbol]
    require(matches and all(r.get("coin_id") == coin and r.get("base") == symbol and
                            r.get("expired_at") is None for _, r in matches), "Unresolved token or ticker collision")
    report.update(coin=coin, symbol=symbol, venue=doc["params"]["id"], mapping_receipt=doc["result_id"],
                  mapping_saved_at=doc["saved_at"], ticker_indexes=[i for i, _ in matches],
                  status="identity_only")


def amount(value):
    require(isinstance(value, str) and len(value) <= 60 and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value),
            "Use nonnegative decimal strings in token units")
    return Decimal(value)


def verify(report, terms, host, edition, round_id, notice_id, cutoff):
    required = {"program", "coin", "symbol", "edition", "round", "source", "network",
                "passage", "published_date", "distribution"}
    optional = {"start", "end_exclusive", "claim_deadline", "listing", "minimum_lead_minutes",
                "pool", "genesis", "unit"}
    require(isinstance(terms, dict) and required <= set(terms) <= required | optional, "Check notice fields")
    require(all(isinstance(v, str) and v.isprintable() and v.strip() == v and v and v != "-" for v in
                (host, edition, round_id, notice_id, terms["passage"], terms["network"])),
            "Identify the official notice and its relevant passage")
    require((terms["program"], terms["coin"], terms["symbol"], terms["edition"], terms["round"]) ==
            (report["program"], report["coin"], report["symbol"], edition, round_id),
            "Wrong program, jurisdiction, round or asset")
    url = urlsplit(terms["source"])
    require(url.scheme == "https" and url.netloc == host == url.hostname and not url.query and not url.fragment
            and re.fullmatch(r"[a-z0-9][a-z0-9.-]+[.][a-z]+", host)
            and re.fullmatch(r"[A-Za-z0-9_-]+", notice_id)
            and url.path.rstrip("/").split("/")[-1] == notice_id
            and re.fullmatch(r"/[A-Za-z0-9/_-]+", url.path) and "//" not in url.path, "Check the operator host and notice identifier")
    published = date.fromisoformat(terms["published_date"])
    require(published.isoformat() == terms["published_date"] and published < cutoff.date(), "Need a prior dated announcement or a later cutoff")
    mode = terms["distribution"]
    require(mode in ("automatic", "manual", "unknown"), "Unknown distribution method")
    report.update(status="reviewed_program_notice", source=terms["source"], passage=terms["passage"],
                  program_edition=edition, round=round_id, network=terms["network"], published_date=str(published),
                  distribution=mode, window_hours=None, pool_share_of_genesis_pct=None, latest_announced_credit=None)
    if terms.get("start") is not None or terms.get("end_exclusive") is not None:
        start, end = instant(terms["start"]), instant(terms["end_exclusive"])
        require(start < end, "Invalid eligibility window")
        report.update(start_utc=start.isoformat(), end_exclusive_utc=end.isoformat(),
                      window_hours=(end-start).total_seconds()/3600, window_closed=end <= cutoff)
    if terms.get("claim_deadline") is not None:
        require(mode == "manual", "A distribution time cannot establish a claim deadline")
        deadline = instant(terms["claim_deadline"])
        require(deadline.date() >= published, "Check the notice and deadline dates")
        report["claim_deadline"] = deadline.isoformat()
    if terms.get("listing") is not None or terms.get("minimum_lead_minutes") is not None:
        lead = terms["minimum_lead_minutes"]
        require(mode == "automatic" and type(lead) is int and 0 <= lead <= 525600,
                "Check the automatic distribution rule")
        bound = instant(terms["listing"]) - timedelta(minutes=lead)
        require(bound.date() >= published, "Credit bound predates the announcement")
        report["latest_announced_credit"] = bound.isoformat()
    if terms.get("pool") is not None or terms.get("genesis") is not None:
        require(terms["unit"] == report["symbol"], "Token units do not match")
        pool, genesis = amount(terms["pool"]), amount(terms["genesis"])
        require(0 < pool <= genesis, "Check program allocation and supply basis")
        with localcontext() as ctx:
            ctx.prec = 80
            report.update(pool=terms["pool"], genesis=terms["genesis"],
                          pool_share_of_genesis_pct=str(pool * 100 / genesis))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("categories")
    parser.add_argument("--program", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--mapping", nargs=3, metavar=("RESULT_ID", "COIN_ID", "SYMBOL"))
    parser.add_argument("--notice", nargs=5, metavar=("HOST", "EDITION", "ROUND", "NOTICE_ID", "TERMS_JSON"))
    args = parser.parse_args()
    cutoff = instant(args.as_of)
    doc = receipt(args.categories, "market.categories.markets", cutoff)
    report = discover(doc, args.program)
    report["as_of"] = cutoff.isoformat()
    if args.mapping:
        value, coin, symbol = args.mapping
        identity(receipt(value, "market.derivatives.exchange_details", cutoff,
                         data_directory(args.categories)), report, coin, symbol)
    if args.notice:
        require(args.mapping, "Verify the listed token before evaluating terms")
        host, edition, round_id, notice_id, raw = args.notice
        verify(report, json.loads(raw, object_pairs_hook=distinct_fields), host, edition, round_id, notice_id, cutoff)
    return report


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except (ValueError, TypeError, OSError, KeyError, AttributeError, ArithmeticError) as exc:
        reason = str(exc) if type(exc) is ValueError else "Missing or invalid evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

"""Compare dated coin market caps and classify separately reviewed investor disclosures."""
import argparse
from datetime import date, datetime, timezone
from decimal import Decimal, localcontext
import json
import sys
import re
from urllib.parse import urlsplit

from skill_inputs import data_directory, read_input


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_fields(items):
    value = dict(items)
    check(len(items) == len(value), "Duplicate JSON field")
    return value


def instant(value):
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() is not None, "Time zone missing")
    return stamp.astimezone(timezone.utc)


def terms(doc, group, name, cutoff):
    check(not any(d.get(k) for d in (doc, doc["result"])
                  for k in ("partial", "truncated", "error")), "Incomplete page")
    rows = doc["result"][group]
    check(isinstance(rows, list) and 0 < len(rows) == doc.get("row_count", len(rows)),
          "Empty or inconsistent page")
    index = {r["id"]: r for r in rows}
    check(len(index) == len(rows), "Ambiguous " + name)
    saved = instant(doc["saved_at"])
    check(saved <= cutoff, "Receipt after cutoff")
    return index, saved


def text(value):
    check(isinstance(value, str) and 0 < len(value) <= 160 and value.strip() == value
          and value.isprintable() and value.lower() not in {"unknown", "null", "none", "n/a"},
          "Unresolved name or reference")
    return value


def tag(value):
    check(re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", text(value)), "Use a stable lowercase ID")
    return value


def labels(values, category, leads, hosts, investors, cutoff):
    actions = {}
    sources = {}
    companies = {}
    for value in values:
        row = json.loads(value, object_pairs_hook=unique_fields)
        check(isinstance(row, dict) and set(row) == {
            "category", "coin", "investor", "issuer", "event", "kind", "url", "date", "section"
        }, "Incomplete or unexpected evidence")
        coin = row["coin"]
        check(coin in leads and row["category"] == category, "Evidence outside selected leads")
        published = date.fromisoformat(row["date"])
        check(published.isoformat() == row["date"] and published < cutoff.date(),
              "Require a complete publication day before cutoff")
        source = urlsplit(row["url"])
        check(source.scheme == "https" and source.netloc in hosts and source.hostname == source.netloc
              and not source.query and not source.fragment and len(source.path) > 1
              and re.fullmatch(r"/[a-zA-Z0-9_./-]+", source.path), "Check the official page")
        check(row["kind"] in ("financing_round", "incubation", "token_investment", "other_backing"),
              "Use an explicit disclosure class")
        text(row["section"])
        check(text(row["investor"]) in investors, "Unrecognized investor or affiliate")
        issuer = tag(row["issuer"])
        event = tag(row["event"])
        check(companies.setdefault(coin, issuer) == issuer, "Conflicting company mapping")
        key = (issuer, event)
        signature = (coin, row["kind"])
        check(sources.setdefault((row["url"], issuer), (key, signature, row["date"])) ==
              (key, signature, row["date"]), "One primary report maps to conflicting actions")
        item = actions.setdefault(key, dict(coin=coin, issuer=issuer, event=event, kind=row["kind"],
                                            first_reviewed_date=row["date"], urls=[]))
        check((item["coin"], item["kind"]) == signature, "Conflicting event identity or class")
        item["first_reviewed_date"] = min(item["first_reviewed_date"], row["date"])
        if row["url"] not in item["urls"]:
            item["urls"].append(row["url"])
    return list(actions.values())


def run(args):
    cutoff = instant(args.as_of)
    first = read_input(args.categories, dataset="market.categories.markets")
    second = read_input(args.markets, data_directory(args.categories), "market.coins.markets")
    cats, first_saved = terms(first, "categories", "category", cutoff)
    coins, second_saved = terms(second, "coins", "asset", cutoff)
    if first["params"].get("view") == "volume_top100":
        check(first["result"]["pool"]["selected"] == len(cats) <= 100, "Unexpected category count")
    check(second["params"]["vs_currency"] == "usd", "Use a USD market page")
    cat = cats[args.category]
    check("portfolio" in cat["name"].lower() and cat["name"] == text(args.name),
          "Expected exact portfolio category name")
    base = instant(cat["updated_at"])
    check(base <= first_saved, "Future portfolio update")
    leads = cat["top_3_coins_id"]
    check(isinstance(leads, list) and 1 <= len(leads) <= 3 and len(set(leads)) == len(leads)
          and all(tag(coin) for coin in leads), "Invalid portfolio sample")
    check(0 <= args.max_skew_seconds <= 86400, "Choose a comparison limit of at most one day")
    stamps = [base]
    assets = []
    for coin in leads:
        check(coin in coins, "A lead is missing from the coin market page")
        row = coins[coin]
        stamp = instant(row["last_updated"])
        check(stamp <= second_saved, "Future coin update")
        stamps.append(stamp)
        amount = row["market_cap"]
        check(type(amount) in (int, float) and Decimal(str(amount)).is_finite() and amount > 0,
              "Expected positive USD market capitalization for every lead")
        assets.append(dict(coin=coin, name=text(row["name"]), symbol=text(row["symbol"]),
                           market_cap_usd=amount, updated_at=row["last_updated"]))
    skew = (max(stamps) - min(stamps)).total_seconds()
    check(skew <= args.max_skew_seconds, "Market and portfolio observations too far apart")
    check(all(i.casefold() in args.name.casefold() and len(i) >= 2 for i in args.investor),
          "Investor label absent from the portfolio category name")
    actions = labels(args.disclosure, args.category, leads, set(args.host), set(args.investor), cutoff)
    linked = {r["coin"] for r in actions}
    funded = {r["coin"] for r in actions if r["kind"] == "financing_round"}
    with localcontext() as context:
        context.prec = 40
        values = {r["coin"]: Decimal(str(r["market_cap_usd"])) for r in assets}
        total = sum(values.values())
        def share(ids):
            return format(100 * sum(values[i] for i in sorted(ids)) / total, ".6f")
        for asset in assets:
            coin = asset["coin"]
            asset["sample_cap_pct"] = share([coin])
            asset["observed_classes"] = sorted({r["kind"] for r in actions if r["coin"] == coin})
        return dict(category=args.category, portfolio=cat["name"], as_of=args.as_of,
                    category_updated=cat["updated_at"], observed_skew_seconds=skew,
                    saved_ids=[first["result_id"], second["result_id"]], assets=assets,
                    sample_cap_usd=str(total), disclosures=actions,
                    unmatched_leads=[c for c in leads if c not in linked],
                    linked_sample_cap_pct=share(linked) if linked else None,
                    named_financing_rounds_in_evidence=sum(a["kind"] == "financing_round"
                                                           for a in actions) if actions else None,
                    round_linked_sample_cap_pct=share(funded) if funded else None,
                    investor_position_value=None, capital_deployed=None, complete_round_count=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("categories")
    parser.add_argument("--markets", required=True)
    parser.add_argument("--category", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--max-skew-seconds", type=int, default=1800)
    parser.add_argument("--investor", action="append", default=[])
    parser.add_argument("--host", action="append", default=[])
    parser.add_argument("--disclosure", action="append", default=[])
    args = parser.parse_args()
    try:
        print(json.dumps(run(args), allow_nan=False, sort_keys=True))
    except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError) as exc:
        print(json.dumps(dict(status="insufficient_evidence", reason=str(exc))))
        sys.exit(2)


if __name__ == "__main__":
    main()

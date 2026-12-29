"""Rank frozen thirty-day unlock schedules against float and ordinary reported turnover."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from statistics import median

getcontext().prec = 100


class EvidenceError(ValueError):
    pass


def require(test, why):
    if not test:
        raise EvidenceError(why)


def stamp(v):
    t = datetime.fromisoformat(v)
    require(t.utcoffset() is not None, "Specify a time zone")
    return t.astimezone(timezone.utc).timestamp()


def integer(n, minimum=0):
    require(type(n) is int and n >= minimum, "Invalid count or height")
    return n


def amount(v, positive=False):
    require(type(v) in (str, int, float, Decimal) and len(str(v)) <= 90, "Missing numeric input")
    n = Decimal(str(v))
    require(
        n.is_finite() and -90 <= n.as_tuple().exponent <= 90 and n >= 0 and (not positive or n > 0),
        "Invalid numeric input",
    )
    return n


def unique(items, minimum=1):
    require(
        len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or duplicate key"
    )
    return items


def source(v):
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s]+", v), "Give a reviewed public source URL")
    return v


def expect(doc, dataset, version="1.0.0"):
    require(
        doc["dataset_id"] == dataset and doc["dataset_version"] == version, "Unexpected dataset or version"
    )
    return doc["params"], doc["result"]


def strict_pairs(pairs):
    require(len(pairs) == len(dict(pairs)), "Duplicate JSON field")
    return dict(pairs)


def run(analyze):
    p = argparse.ArgumentParser(description=analyze.__doc__, allow_abbrev=False)
    p.add_argument("first", nargs="?", help="Primary saved Aleph document")
    p.add_argument("--add", action="append", default=[], help="Additional ID in the primary directory")
    p.add_argument("--case", required=True, help="Reviewed facts and analysis choices as JSON")
    p.add_argument("--as-of", required=True, help="UTC evidence cutoff with an explicit offset")
    a = p.parse_args()
    try:
        case = json.loads(a.case, object_pairs_hook=strict_pairs, parse_float=Decimal)
        require(type(case) is dict, "Expected a case object")
        cutoff = stamp(a.as_of)
        docs = []
        if a.first:
            from skill_inputs import read_input, data_directory

            docs = [read_input(a.first)] + [read_input(i, directory=data_directory(a.first)) for i in a.add]
            unique([r["result_id"] for r in docs])
        else:
            require(not a.add, "Missing first document")
        for d in docs:
            require(
                re.fullmatch("[a-f0-9]{32}", d["result_id"]) and stamp(d["saved_at"]) <= cutoff,
                "Unidentified or future evidence",
            )
            for layer in (d, d["result"], d["result"].get("meta", {})):
                require(
                    not any(
                        layer.get(k)
                        for k in ("partial", "truncated", "has_more", "next_cursor", "error", "errors")
                    ),
                    "Incomplete response",
                )
        output = analyze(case, docs, cutoff)
        output.update(
            as_of=a.as_of, receipts=[{"id": d["result_id"], "saved_at": d["saved_at"]} for d in docs]
        )
        print(json.dumps(output, allow_nan=False, default=lambda x: format(x, "f")))
    except (
        ValueError,
        KeyError,
        IndexError,
        AttributeError,
        ArithmeticError,
        TypeError,
        RecursionError,
        OSError,
    ) as e:
        print(
            json.dumps(
                dict(
                    status="insufficient_evidence",
                    reason=str(e) if isinstance(e, EvidenceError) else "Missing or malformed evidence",
                )
            )
        )
        sys.exit(2)


def clock(r, cutoff):
    known = stamp(r["known_by"])
    require(
        known <= cutoff
        and (r.get("published_at") is None or stamp(r["published_at"]) <= known)
        and (r.get("edited_at") is None or stamp(r["published_at"]) <= stamp(r["edited_at"]) <= known),
        "Evidence postdates the cutoff or has conflicting clocks",
    )
    return known


def provenance(row, cutoff):
    source(row["source"])
    clock(row, cutoff)
    return row["source"]


DAY = 86400


def analyze(c, docs, cutoff):
    """Preserve missing schedules, prices and volume days in the original peer set."""
    require(docs, "Missing reference board")
    universe = unique(c["ids"], 2)
    end = integer(c["last_midnight"], 1)
    require(end % DAY == 0 and 0 <= cutoff - end < 2 * DAY, "Need a recent completed UTC grid")
    grid = [end - i * DAY for i in range(7)]
    p, board = expect(docs[0], "market.coins.markets")
    require(
        p["vs_currency"] == "usd"
        and p["ids"].split(",") == universe
        and p["page"] == 1
        and p["per_page"] >= len(universe)
        and 0 <= cutoff - stamp(docs[0]["saved_at"]) <= 900,
        "Wrong peer set, stale page or wrong currency",
    )
    available, volume, schedules = {}, {}, {}
    for row in board["coins"]:
        key = row["id"]
        require(key in universe and key not in available, "Unexpected or duplicate coin")
        if row.get("last_updated"):
            t = stamp(row["last_updated"])
            require(t <= stamp(docs[0]["saved_at"]), "Future market observation")
            if cutoff - t <= 900:
                available[key] = row
                continue
        available[key] = {}
    for doc in docs[1:]:
        p, data = expect(doc, "market.coin_charts.market_chart_range")
        key = p["id"]
        require(
            key in universe
            and key not in volume
            and p["vs_currency"] == "usd"
            and p["interval"] == "daily"
            and p["from"] <= grid[-1]
            and end <= p["to"] <= stamp(doc["saved_at"]),
            "Wrong history or ID",
        )
        by_day = {}
        for r in data["volumes"]:
            t = integer(r["timestamp_ms"])
            if t < grid[-1] * 1000 or t > end * 1000:
                continue
            require(t % (DAY * 1000) == 0 and t // 1000 not in by_day, "Off-grid or duplicate volume")
            by_day[t // 1000] = amount(r["volume_24h"]) if r.get("volume_24h") is not None else None
        volume[key] = [by_day.get(day) for day in grid]
    if c["missing_charts"]:
        unique(c["missing_charts"])
    require(
        not set(c["missing_charts"]) & set(volume)
        and set(universe) == set(volume) | set(c["missing_charts"]),
        "Identify each unavailable chart",
    )
    for record in c["schedules"]:
        key = record["id"]
        require(key in universe and key not in schedules, "Duplicate or unrecognized schedule")
        ref = provenance(record, cutoff)
        require(
            record["version"]
            and record["basis"] == "fixed"
            and stamp(record["through"]) >= cutoff + 30 * DAY,
            "Need a fixed version covering the whole horizon",
        )
        units, events = amount(0), []
        for r in record["events"]:
            if r.get("type", "cliff") == "linear":
                require(
                    "at" not in r and "units" not in r and c.get("scope") and record.get("program"),
                    "A linear program needs a stated scope and its own allocation",
                )
                start, end_of_program = stamp(r["start"]), stamp(r["end"])
                require(
                    start < end_of_program and start <= cutoff and cutoff + 30 * DAY <= end_of_program,
                    "Need uninterrupted fixed accrual through the entire horizon",
                )
                seconds = integer(r["duration_days"], 1) * DAY
                require(
                    end_of_program - start == seconds and r["method"] == "uniform",
                    "Program duration or accrual method mismatch",
                )
                units += amount(r["allocation"], True) * 30 / r["duration_days"]
            else:
                require(
                    r.get("type", "cliff") == "cliff" and cutoff < stamp(r["at"]) <= cutoff + 30 * DAY,
                    "Unsupported event or event outside the declared horizon",
                )
                units += amount(r["units"], True)
            events.append(r["event"])
        if events:
            unique(events)
        schedules[key] = (units, ref, record["version"], events)
    programs = {r["id"]: r.get("program") for r in c["schedules"]}
    rows = []
    for key in universe:
        unlock, ref, version, events = schedules.get(key, (None, None, None, []))
        info = available.get(key, {})
        float_units, price = [
            amount(info[k]) if info.get(k) is not None else None
            for k in ("circulating_supply", "current_price")
        ]
        samples = [v for v in volume.get(key, []) if v is not None]
        normal = median(samples) if len(samples) == 7 else None
        rows.append(
            dict(
                id=key,
                source=ref,
                program=programs.get(key),
                version=version,
                events=events,
                scheduled_units=unlock,
                circulating=float_units,
                usd_price=price,
                covered_days=len(samples),
                median_volume_usd=normal,
                float_pct=100 * unlock / float_units if unlock is not None and float_units else None,
                turnover_days=unlock * price / normal if unlock is not None and price and normal else None,
            )
        )
    eligible = {}
    for name in ("float_pct", "turnover_days"):
        values = [r[name] for r in rows if r[name] is not None]
        eligible[name] = len(values)
        for r in rows:
            r[name + "_rank"] = (
                1 + sum(v > r[name] for v in values) if r[name] is not None and len(values) > 1 else None
            )
    return dict(
        status="ranked" if max(eligible.values()) >= 2 else "insufficient_peers",
        scope=c.get("scope", "Verified dated events"),
        eligible=eligible,
        rows=rows,
        grid=grid,
        claims=None,
        sales=None,
        hypothetical_schedules=c.get("hypothetical") is True,
    )


if __name__ == "__main__":
    run(analyze)

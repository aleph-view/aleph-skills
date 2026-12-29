"""Review shared direct oracle feeds across selected Ethereum lending markets."""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, getcontext

getcontext().prec = 100
ZERO = "0x" + "0" * 40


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


def unique(items, minimum=1):
    require(
        len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or duplicate key"
    )
    return items


def address(v, zero=False):
    require(
        isinstance(v, str) and re.fullmatch("0x[0-9a-fA-F]{40}", v) and (zero or v != ZERO),
        "Missing or invalid address",
    )
    return v.lower()


def word(v):
    require(re.fullmatch("0x[0-9a-fA-F]{64}", v), "Invalid hash or word")
    return v.lower()


def qty(v):
    require(re.fullmatch("0x(?:0|[1-9a-f][a-f0-9]{0,63})", v), "Invalid RPC quantity")
    return int(v, 16)


def source(v):
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s]+", v), "Give a reviewed public source URL")
    return v


def single(rows):
    require(type(rows) is list and len(rows) == 1, "Expected one record")
    return rows[0]


def expect(doc, dataset, version="1.0.0"):
    require(
        doc["dataset_id"] == dataset and doc["dataset_version"] == version, "Unexpected dataset or version"
    )
    return doc["params"], doc["result"]


def call(doc, contract, block, selector, arg="", size=1, chain="ethereum"):
    p, d = expect(doc, chain + ".eth_call")
    tx = p["transaction"]
    if arg != "":
        arg = int(address(arg), 16) if type(arg) is str else integer(arg)
        arg = format(arg, "064x")
    require(
        set(tx) == {"to", "input"}
        and address(tx["to"]) == address(contract)
        and tx["input"].lower() == "0x" + selector + arg
        and qty(p["block"]) == integer(block, 1),
        "Wrong block, contract, function or arguments",
    )
    result = single(d["calls"])["return_data"]
    require(re.fullmatch("0x[0-9a-fA-F]{" + str(64 * size) + "}", result), "Unexpected ABI response length")
    fields = [int(result[j : j + 64], 16) for j in range(2, len(result), 64)]
    return fields[0] if size == 1 else fields


def as_address(n, zero=False):
    return address(f"0x{n:040x}", zero)


def header(doc, number, chain="ethereum", head_hash=None):
    p, d = expect(doc, chain + ".eth_get_block_by_number")
    r = single(d["blocks"])["block"]
    target = hex(integer(number, 1))
    if head_hash is not None:
        require(
            p["block"] == "latest"
            and word(head_hash) == word(r["hash"])
            and 0 <= stamp(doc["saved_at"]) - qty(r["timestamp"]) <= 30,
            "Unmatched or stale observed head",
        )
    else:
        require(p["block"] == target, "An explicit height is required")
    require(
        r["number"] == target
        and p["full_transactions"] is False
        and qty(r["timestamp"]) <= stamp(doc["saved_at"]),
        "Wrong block or observation time",
    )
    word(r["hash"])
    return r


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


def anchored(docs, height, chain="ethereum", head_hash=None):
    block = header(docs[0], height, chain, head_hash)
    t = qty(block["timestamp"])
    require(all(stamp(d["saved_at"]) >= t for d in docs), "Receipt predates block")
    return t


def analyze(c, docs, cutoff):
    """Identify configured overlap and prioritize stale or invalid rounds without summing exposures."""
    markets = c["markets"]
    asset = address(c["asset"])
    unique([m["name"] for m in markets], 2)
    unique([address(m["oracle"]) for m in markets])
    if c.get("mode") == "directory":
        require(not docs and "height" not in c and c["revision"], "Separate documentary and live evidence")
        listed, sources = defaultdict(list), []
        for m in markets:
            require(
                address(m["asset"]) == asset and m["revision"] == c["revision"],
                "Inconsistent asset or address book revision",
            )
            listed[address(m["listed_source"])].append(m["name"])
            sources.append(provenance(m, cutoff))
        unique(sources, 2)
        return dict(
            status="documented_overlap",
            asset=asset,
            revision=c["revision"],
            sources=sources,
            oracles={m["name"]: address(m["oracle"]) for m in markets},
            listed_sources=listed,
            shared_listings={k: v for k, v in listed.items() if len(v) > 1},
            verified_onchain=None,
            feed_freshness=None,
            fallback_used=None,
            value_at_risk=None,
        )
    require(c.get("mode", "pinned") == "pinned", "Unknown analysis mode")
    h = c["height"]
    distinct = list(dict.fromkeys(address(m["direct_feed"]) for m in markets))
    start_index = 1 + 2 * len(markets)
    require(
        len(docs) == start_index + len(distinct), "Need source and fallback per oracle and one round per feed"
    )
    when = anchored(docs, h)
    feeds, backups = defaultdict(list), defaultdict(list)
    rows, rounds = [], {}
    for i, m in enumerate(markets):
        ref = provenance(m, cutoff)
        oracle = address(m["oracle"])
        threshold = integer(m["heartbeat_seconds"], 1)
        basis = m.get("threshold_basis", "documented_heartbeat")
        require(basis in ("documented_heartbeat", "review_threshold"), "Unknown round age threshold basis")
        origin, backup = docs[1 + i * 2 : 3 + i * 2]
        feed = as_address(call(origin, oracle, h, "92bf2be0", asset))
        fallback = as_address(call(backup, oracle, h, "6210308c"), True)
        require(
            feed == address(m["direct_feed"]) and m["interface"] == "AggregatorV3",
            "Need a documented direct feed, not an unverified adapter",
        )
        values = call(docs[start_index + distinct.index(feed)], feed, h, "feaf968c", size=5)
        rid, answer, start, update, answered = values
        require(
            update <= when
            and rid < 2**80
            and answered < 2**80
            and rounds.setdefault(feed, (values, threshold, basis)) == (values, threshold, basis),
            "Inconsistent feed snapshots or heartbeat",
        )
        valid = 0 < rid <= answered and 0 < answer < 2**255 and 0 < start <= update
        age = when - update if update else None
        state = "invalid_round" if not valid else "stale" if age > threshold else "within_threshold"
        if state == "stale" and basis == "review_threshold":
            state = "above_review_threshold"
        feeds[feed].append(m["name"])
        if fallback != ZERO:
            backups[fallback].append(m["name"])
        rows.append(
            dict(
                market=m["name"],
                oracle=oracle,
                feed=feed,
                backup=None if fallback == ZERO else fallback,
                round=rid,
                updated=update,
                age_seconds=age,
                threshold_basis=basis,
                threshold_seconds=threshold,
                heartbeat_seconds=threshold if basis == "documented_heartbeat" else None,
                status=state,
                source=ref,
            )
        )
    shared = {k: v for k, v in feeds.items() if len(v) > 1}
    return dict(
        status="configured_dependencies",
        height=h,
        asset=asset,
        markets=rows,
        shared_feeds=shared,
        shared_backups={k: v for k, v in backups.items() if len(v) > 1},
        review_first=[r["market"] for r in rows if r["status"] != "within_threshold"],
        fallback_used=None,
        value_at_risk=None,
    )


if __name__ == "__main__":
    run(analyze)

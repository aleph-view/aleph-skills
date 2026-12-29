"""Counterfactual pool output for one observed, already settled swap."""

import argparse
import json
import re
import sys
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


def single(rows):
    require(type(rows) is list and len(rows) == 1, "Expected one record")
    return rows[0]


def expect(doc, dataset, version="1.0.0"):
    require(
        doc["dataset_id"] == dataset and doc["dataset_version"] == version, "Unexpected dataset or version"
    )
    return doc["params"], doc["result"]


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


def rows(pair, height):
    block = header(pair[0], height)
    require(stamp(pair[1]["saved_at"]) >= qty(block["timestamp"]), "Receipts predate the block")
    p, data = expect(pair[1], "ethereum.eth_get_block_receipts")
    hashes = [word(x) for x in block["transactions"]]
    require(
        p == {"block": hex(height)} and len(set(hashes)) == len(hashes) == len(data["receipts"]),
        "Need every transaction receipt for the same block",
    )
    events = []
    gas = 0
    for i, item in enumerate(sorted(data["receipts"], key=lambda r: qty(r["receipt"]["transactionIndex"]))):
        r = item["receipt"]
        require(
            qty(r["transactionIndex"]) == i
            and word(r["transactionHash"]) == hashes[i]
            and word(r["blockHash"]) == block["hash"]
            and qty(r["blockNumber"]) == height
            and r["status"] in ("0x0", "0x1")
            and (not r["logs"] or r["status"] == "0x1"),
            "Receipt does not match its block",
        )
        gas += qty(r["gasUsed"])
        for e in r["logs"]:
            require(
                word(e["blockHash"]) == block["hash"]
                and qty(e["blockNumber"]) == height
                and qty(e["transactionIndex"]) == i
                and word(e["transactionHash"]) == hashes[i]
                and qty(e["logIndex"]) == len(events)
                and e["removed"] is False,
                "Missing, removed or conflicting log",
            )
            events.append((i, hashes[i], len(events), address(e["address"]), e["topics"], e["data"]))
    require(gas == qty(block["gasUsed"]), "Unreconciled block gas")
    return block, events


SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"

SYNC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"


def decode(data, n):
    require(re.fullmatch("0x[0-9a-fA-F]{" + str(64 * n) + "}", data), "Unexpected event layout")
    return [int(data[i : i + 64], 16) for i in range(2, len(data), 64)]


def quote(state, side, raw):
    return 997 * raw * state[1 - side] // (1000 * state[side] + 997 * raw)


def analyze(c, docs, cutoff):
    """Measure output sensitivity to earlier swaps under a fixed 30 bps model."""
    require(len(docs) == 2, "Need the block and all receipts")
    pool, target, index = address(c["pool"]), word(c["transaction"]), integer(c["log_index"])
    block, logs = rows(docs, c["height"])
    history = []
    pending = None
    for i, tx, j, emitter, topics, data in logs:
        if emitter != pool:
            continue
        if topics == [SYNC]:
            require(pending is None, "Unpaired reserve update before target")
            pending = (tx, j, decode(data, 2))
            continue
        if not topics or topics[0] != SWAP:
            require(pending is None, "Non-swap reserve update before target")
            continue
        require(len(topics) == 3 and pending and pending[:2] == (tx, j - 1), "Unpaired swap")
        for field in topics[1:]:
            require(int(word(field), 16) < 2**160, "Malformed event address")
        _, _, after = pending
        pending = None
        legs = decode(data, 4)
        side = int(legs[1] > 0)
        raw, out = legs[side], legs[3 - side]
        require(raw and out and not legs[1 - side] and not legs[2 + side], "Need a single directional swap")
        before = [after[k] - legs[k] + legs[k + 2] for k in (0, 1)]
        require(
            all(0 < n < 2**112 for n in before + after) and (not history or history[-1]["after"] == before),
            "Broken reserve chain",
        )
        modeled = quote(before, side, raw)
        require(modeled == out, "30 bps constant-product model does not reproduce the observed fill")
        if (tx, j) == (target, index):
            require(
                not history or history[-1]["transaction"] != tx, "Earlier same-pool leg belongs to target"
            )
            opening = history[0]["before"] if history else before
            counter = quote(opening, side, raw)
            require(counter > 0, "Counterfactual rounds to zero")
            delta = counter - out
            return dict(
                status="conditional_replay",
                height=c["height"],
                block_hash=block["hash"],
                pool=pool,
                transaction=tx,
                log_index=j,
                prior_swaps=history,
                input_side=side,
                input_raw=raw,
                before=before,
                after=after,
                opening=opening,
                output_raw=out,
                no_prior_swaps_raw=counter,
                output_shortfall_raw=delta,
                shortfall_bps=Decimal(10000 * delta) / counter,
                model_residual_raw=out - modeled,
                causal_loss=None,
                trader_proceeds=None,
            )
        history.append(dict(transaction=tx, log_index=j, before=before, after=after))
    require(False, "Target swap not found")


if __name__ == "__main__":
    run(analyze)

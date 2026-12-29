"""Audit one publisher's position on a specific claim independently of its truth."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, getcontext
from urllib.parse import urlsplit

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


def unique(items, minimum=1):
    require(
        len(items) >= minimum and all(items) and len(set(items)) == len(items), "Missing or duplicate key"
    )
    return items


def source(v):
    require(re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s]+", v), "Give a reviewed public source URL")
    return v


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


def official(url, domain):
    from urllib.parse import urlsplit

    u = urlsplit(source(url))
    require(
        re.fullmatch(r"[a-z0-9.-]+", domain)
        and "." in domain
        and u.hostname
        and (u.hostname == domain or u.hostname.endswith("." + domain))
        and not u.username
        and not u.password,
        "Source domain does not match the reviewed issuer",
    )


def clock(r, cutoff):
    known = stamp(r["known_by"])
    require(
        known <= cutoff
        and (r.get("published_at") is None or stamp(r["published_at"]) <= known)
        and (r.get("edited_at") is None or stamp(r["published_at"]) <= stamp(r["edited_at"]) <= known),
        "Evidence postdates the cutoff or has conflicting clocks",
    )
    return known


def analyze(c, docs, cutoff):
    """Follow a primary statement through explicit corrections, contradictions and retractions."""
    require(
        not docs and c["claim"] and c["issuer"],
        "Supply the original atomic claim and reviewed source records",
    )
    rows = c["records"]
    unique([r["id"] for r in rows])
    versions, contrary, confirming, copies = [], [], [], []
    observed = set()
    known = None
    for r in rows:
        t = clock(r, cutoff)
        require(
            r["claim"] == c["claim"] and r["origin"] and r["value"] and source(r["url"]),
            "Unrelated or incomplete assertion",
        )
        kind = r["kind"]
        if kind in ("assert", "correct", "withdraw"):
            official(r["url"], c["domain"])
            require(
                r["origin"] == c["issuer"] and (known is None or t >= known),
                "Wrong publisher or reversed observation sequence",
            )
            if not versions:
                require(
                    kind == "assert" and r.get("published_at") and not r.get("replaces"),
                    "Missing original publication",
                )
            else:
                old = versions[-1]
                require(
                    kind != "assert"
                    and old["kind"] != "withdraw"
                    and r["replaces"] == old["id"]
                    and r["old_value"] == old["value"]
                    and r["value"] != old["value"]
                    and r["explicit"] is True,
                    "A difference or disappearance alone is not a correction",
                )
            versions.append(r)
            known = t
        else:
            require(
                kind in ("contradict", "confirm", "copy")
                and versions
                and r["about"] in {v["id"] for v in versions},
                "Identify the exact version challenged or supported",
            )
            prior = next(v for v in versions if v["id"] == r["about"])
            require(t >= clock(prior, cutoff), "Reference predates the cited version")
            key = r["about"], r["origin"]
            host = urlsplit(r["url"]).hostname
            if (
                kind == "copy"
                or key in observed
                or r["origin"] == c["issuer"]
                or host == c["domain"]
                or host.endswith("." + c["domain"])
            ):
                copies.append(r["id"])
                continue
            require(
                (kind == "confirm") == (r["value"] == prior["value"]),
                "Evidence direction conflicts with value",
            )
            observed.add(key)
            (contrary if kind == "contradict" else confirming).append(r)
    require(versions, "Missing primary statement")
    last = versions[-1]
    outcome = {"assert": "no_correction_observed", "correct": "corrected", "withdraw": "withdrawn"}[
        last["kind"]
    ]
    return dict(
        status=outcome,
        claim=c["claim"],
        issuer=c["issuer"],
        history=versions,
        edit_time=last.get("edited_at"),
        latest_value=None if outcome == "withdrawn" else last["value"],
        counterevidence=contrary,
        corroboration=confirming,
        duplicate_or_copy_ids=copies,
        independently_true=None,
        executed=None,
    )


if __name__ == "__main__":
    run(analyze)

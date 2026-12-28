"""Compare the same verified bridge custody inventories at two Solana slots."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
import re
import sys

from skill_inputs import data_directory, read_input


class EvidenceError(ValueError):
    pass


def check(ok, message):
    if not ok:
        raise EvidenceError(message)


def utc(value):
    t = datetime.fromisoformat(value)
    check(t.utcoffset() is not None, "Supply an explicit timezone")
    return t.astimezone(timezone.utc)


def key(value):
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    check(type(value) is str and 32 <= len(value) <= 44, "Expected a public chain key")
    n = 0
    for c in value:
        check(c in alphabet, "Expected a base58 chain key")
        n = n*58 + alphabet.index(c)
    raw = bytes(len(value)-len(value.lstrip("1"))) + n.to_bytes((n.bit_length()+7)//8, "big")
    check(len(raw) == 32 and any(raw), "Expected a nonzero 32-byte key")
    return raw


def derive(program, seed, bump):
    # The operator must obtain canonical bumps from a trusted chain SDK.
    check(re.fullmatch(r"0|[1-9][0-9]{0,2}", bump) and int(bump) <= 255, "Invalid program bump")
    return sha256(seed + bytes([int(bump)]) + program + b"ProgramDerivedAddress").digest()


def identities(entries, mint):
    programs, accounts, names, result = set(), set(), set(), {}
    for name, address, custody_bump, authority_bump in entries:
        check(re.fullmatch(r"[A-Za-z0-9_-]{1,20}", name) and name.lower() not in names,
              "Use a unique short deployment label")
        program = key(address)
        check(program not in programs and program != mint, "Repeated or ambiguous deployment")
        custody = derive(program, b"custody" + mint, custody_bump)
        authority = derive(program, b"token_minter", authority_bump)
        check(custody != authority and not {custody, authority} & accounts, "Overlapping custody identities")
        names.add(name.lower())
        programs.add(program)
        accounts.update([custody, authority])
        result[name] = (custody, authority)
    return result


def units(raw, decimals):
    return format(Decimal(raw).scaleb(-decimals), "f")


def balances(doc, args, slot, identities):
    data, params = doc["result"], doc["params"]
    check(re.fullmatch(r"[0-9a-f]{32}", doc["result_id"]) and not any(s.get(k) for s in (doc, data)
          for k in ("partial", "error", "truncated", "has_more")), "Require complete saved pages")
    check(utc(doc["saved_at"]) <= utc(args.as_of), "Evidence later than cutoff")
    snap, = data["snapshot"]
    rows = data["holders"]
    check(type(rows) is list and type(snap["account_count"]) is int
          and snap["account_count"] == len(rows) > 0 and type(params.get("limit", 1000)) is int
          and len(rows) <= params.get("limit", 1000) <= 10000, "Empty or inconsistent page")
    check(params["mint"] == snap["token_address"] == args.mint
          and type(params["slot"]) is type(snap["slot"]) is int and params["slot"] == snap["slot"] == slot
          and snap["sort_by"] == params.get("sort_by", "balance_desc") == "balance_desc",
          "Mint, slot or ordering mismatch")
    requested = {account: (name, authority) for name, (account, authority) in identities.items()}
    matched = {}
    for index, row in enumerate(rows):
        address = key(row["token_account"])
        if address not in requested:
            continue
        name, authority = requested[address]
        check(name not in matched, "Duplicate custody row")
        check(key(row["owner_address"]) == authority, "Unexpected custody authority")
        raw, scaled = row["balance_raw"], row["balance_tokens"]
        check(re.fullmatch(r"0|[1-9][0-9]{0,19}", raw) and int(raw) < 2**64, "Invalid raw quantity")
        check(re.fullmatch(r"\d{1,20}(?:\.\d{1,24})?", scaled)
              and Decimal(scaled) == Decimal(units(int(raw), args.decimals)), "Mint decimals or quantity disagree")
        matched[name] = (int(raw), index)
    check(len(matched) == len(identities), "A required custody account is absent from this page")
    return matched


def movement(before, after, decimals):
    delta = after - before
    return dict(opening=units(before, decimals), closing=units(after, decimals),
                change=units(delta, decimals), change_pct=format(Decimal(delta)*100/before, ".8f") if before else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt")
    p.add_argument("--add", required=True)
    p.add_argument("--mint", required=True)
    p.add_argument("--decimals", required=True, type=int)
    p.add_argument("--opening-slot", required=True, type=int)
    p.add_argument("--closing-slot", required=True, type=int)
    p.add_argument("--deployment", nargs=4, action="append", required=True,
                   metavar=("LABEL", "PROGRAM", "CUSTODY_BUMP", "AUTHORITY_BUMP"))
    p.add_argument("--as-of", required=True)
    args = p.parse_args()
    check(0 < args.opening_slot < args.closing_slot and 0 <= args.decimals <= 18,
          "Require increasing slots and valid mint decimals")
    expected = identities(args.deployment, key(args.mint))
    dataset = "solana.get_token_holders_at_slot"
    earlier = read_input(args.receipt, dataset=dataset)
    later = read_input(args.add, directory=data_directory(args.receipt), dataset=dataset)
    check(earlier["result_id"] != later["result_id"] and earlier["dataset_version"] == later["dataset_version"],
          "Use distinct receipts with matching data versions")
    start = balances(earlier, args, args.opening_slot, expected)
    end = balances(later, args, args.closing_slot, expected)
    rows = []
    for name in expected:
        first, i = start[name]
        last, j = end[name]
        rows.append(dict(deployment=name, opening_index=i, closing_index=j,
                         **movement(first, last, args.decimals)))
    total = movement(sum(x for x, _ in start.values()), sum(x for x, _ in end.values()), args.decimals)
    return dict(status="matched_bridge_inventory", opening_slot=args.opening_slot,
                closing_slot=args.closing_slot, decimals=args.decimals, deployments=rows,
                combined=total, settled_transfers=None, net_bridge_flow=None, chain_supply_change=None)


if __name__ == "__main__":
    try:
        print(json.dumps(main(), allow_nan=False))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ArithmeticError, RecursionError) as error:
        reason = str(error) if type(error) is EvidenceError else "Missing or malformed evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

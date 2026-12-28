"""Compare Solana token accounts or analyze previously saved holder snapshots."""
import argparse
from heapq import nsmallest
from itertools import chain
from collections import Counter
from decimal import Decimal
import json
import re

import cohort_balance
import evm_holders
from skill_inputs import data_directory, read_input

HOLDERS = "solana.get_token_holders_at_slot"
MINT_ACCOUNT = "solana.get_account_info"
HOLDER_COUNT = "onchain:holders:solana_holder_count"
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}
LIMIT = 10000  # Holder-account limit on archived owner-ranking receipts.
TOP_LIMIT = 100
CONCENTRATION_BANDS = (1, 10, 20, 50, 100)
PUBKEY = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
SUPPLY = """query HistoricalMintSupply($mint:String!, $slot:String!) {
 Solana(dataset:realtime) {
   before:TokenSupplyUpdates(where:{Block:{Slot:{le:$slot}},Transaction:{Result:{Success:true}},TokenSupplyUpdate:{Currency:{MintAddress:{is:$mint}}}},
     orderBy:{descending:Block_Slot}, limit:{count:2}) { Block{Slot} TokenSupplyUpdate{PostBalance Currency{MintAddress Decimals}} observations:count }
   after:TokenSupplyUpdates(where:{Block:{Slot:{gt:$slot}},Transaction:{Result:{Success:true}},TokenSupplyUpdate:{Currency:{MintAddress:{is:$mint}}}}, limit:{count:1},orderBy:{ascending:Block_Slot}) {Block{Slot} observations:count}
 }
}"""


def prepare(scope, page_number=0, *, archived=False):
    """Only include paused sources when matching previously saved receipts."""
    focus = scope.get("focus_top", TOP_LIMIT)
    if type(focus) is not int or focus not in (10, 20, 50, 100):
        raise ValueError("Use 10, 20, 50 or 100 for focus_top.")
    if scope.get("network") != "solana":
        if not archived:
            raise ValueError("New EVM holder pages are paused. Use saved receipts or a Solana mint and slots.")
        return evm_holders.prepare(scope, page_number)
    if page_number:
        raise ValueError("The Alchemy holder snapshot has a single account limit.")
    if not PUBKEY.fullmatch(scope.get("token") or ""):
        raise ValueError("Supply the verified Solana network and mint address.")
    cutoffs = evm_holders.ordered_cutoffs(scope, "slot")
    mint = scope["token"]
    requests = {str(slot): {
        "holders": dict(method="rest", dataset_id=HOLDERS, as_file=True,
                        params=dict(mint=mint, slot=slot, limit=TOP_LIMIT, sort_by="balance_desc")),
        "supply": dict(method="rest", dataset_id=MINT_ACCOUNT, as_file=True,
                       params=dict(address=mint, config=dict(slot=slot, encoding="jsonParsed")))
    } for slot in cutoffs}
    if archived:
        for slot in cutoffs:
            requests[str(slot)]["count"] = dict(method="rest", dataset_id=HOLDER_COUNT, as_file=True,
                                                params=dict(mint=mint, slot=slot))
    return requests


def read_accounts(result, mint, slot, limit):
    snapshot, = result["snapshot"]
    rows = result["holders"]
    if (snapshot["token_address"] != mint or snapshot["slot"] != slot or snapshot["sort_by"] != "balance_desc"
            or snapshot["account_count"] != len(rows) or len(rows) > limit):
        raise ValueError("Historical holder snapshot disagrees with its requested mint, slot or limit.")
    accounts = {}
    for row in rows:
        owner, account, raw = row["owner_address"], row["token_account"], row["balance_raw"]
        if not (PUBKEY.fullmatch(owner or "") and PUBKEY.fullmatch(account or "") and account not in accounts
                and re.fullmatch(r"[0-9]+", raw) and int(raw) > 0):
            raise ValueError("Expected a unique funded token account and its controlling address.")
        accounts[account] = (owner, int(raw))
    return accounts


def supply_at(result, mint, slot):
    panel = result["data"]["Solana"]
    before, after = panel["before"], panel["after"]
    if not before:
        return None, "No indexed supply observation at or before the cutoff."
    latest = int(before[0]["Block"]["Slot"])
    if latest > slot or any(int(r["Block"]["Slot"]) > latest for r in before):
        raise ValueError("Supply observations disagree with the requested slot or ordering.")
    if after and int(after[0]["Block"]["Slot"]) <= slot:
        raise ValueError("The forward supply observation does not follow the cutoff.")
    if latest < slot and not after:
        return None, "The supply index does not bracket the requested slot."
    balances = set()
    for row in before:
        if int(row["Block"]["Slot"]) != latest:
            continue
        update = row["TokenSupplyUpdate"]
        currency = update["Currency"]
        amount, decimals = Decimal(update["PostBalance"]), currency["Decimals"]
        if (currency["MintAddress"] != mint or type(decimals) is not int or not 0 <= decimals <= 255
                or not amount.is_finite() or amount < 0):
            raise ValueError("Invalid historical mint supply.")
        raw = amount.scaleb(decimals)
        if raw != raw.to_integral_value():
            raise ValueError("Supply is not an integer in mint atomic units.")
        balances.add((int(raw), decimals))
    if len(balances) != 1:
        return None, "The latest indexed slot contains multiple supply values."
    raw, decimals = balances.pop()
    return dict(raw=str(raw), decimals=decimals, observed_slot=latest,
                following_slot=int(after[0]["Block"]["Slot"]) if after else None), None


def graphql_tokens(statement):
    return re.findall(r"[_A-Za-z][_0-9A-Za-z]*|[0-9]+|[^\s,]", re.sub(r"#[^\n]*", "", statement))


def match_receipts(requests, receipts):
    matched = {}
    for doc in receipts:
        if doc.get("method") == "graphql":
            variables = doc.get("variables", {})
            slot, kind = str(variables.get("slot")), "supply"
            expected = requests.get(slot, {}).get("holders", {}).get("params", {})
            valid = (bool(expected) and variables == dict(mint=expected["mint"], slot=slot) and not doc["result"].get("errors")
                     and graphql_tokens(doc.get("query", "")) == graphql_tokens(SUPPLY))
        elif doc.get("dataset_id") == MINT_ACCOUNT:
            params = doc.get("params", {})
            slot, kind = str(params.get("config", {}).get("slot")), "supply"
            valid = params == requests.get(slot, {}).get(kind, {}).get("params")
        elif doc.get("dataset_id") == HOLDER_COUNT:
            params = doc.get("params", {})
            slot, kind = str(params.get("slot")), "count"
            valid = params == requests.get(slot, {}).get(kind, {}).get("params")
        else:
            params = doc.get("params", {})
            slot, kind = str(params.get("slot")), "holders"
            expected = requests.get(slot, {}).get(kind, {})
            requested = dict(expected.get("params", {}))
            if params.get("limit") == LIMIT and requested:
                requested["limit"] = LIMIT  # Replay a previous full-population read.
            valid = (doc.get("dataset_id") == HOLDERS and dict({"sort_by":"balance_desc"}, **params) == requested)
        if not valid or (slot, kind) in matched:
            raise ValueError("Unexpected or duplicate receipt for this mint, slot and data request.")
        matched[slot, kind] = doc
    return matched


def mint_supply(doc, mint, slot):
    if doc is None:
        return None, "Supply receipt unavailable."
    if doc.get("method") == "graphql":  # Replay historical v1 receipts.
        return supply_at(doc["result"], mint, slot)
    account, = doc["result"]["accounts"]
    context, = doc["result"]["context"]
    if account["address"] != mint or context["slot"] != slot:
        raise ValueError("The historical mint account does not match the cutoff.")
    if not account["exists"] or account["owner_program"] not in TOKEN_PROGRAMS:
        return None, "The archive did not return an SPL mint at this slot."
    data = account.get("data")
    parsed = data.get("parsed", {}) if isinstance(data, dict) else {}
    if parsed.get("type") != "mint":
        return None, "The archived account has no decoded mint supply."
    info = parsed["info"]
    raw, decimals = info["supply"], info["decimals"]
    if not re.fullmatch(r"[0-9]+", raw) or type(decimals) is not int or not 0 <= decimals <= 255:
        raise ValueError("Invalid historical SPL mint supply.")
    return dict(raw=raw, decimals=decimals, observed_slot=slot), None


def summarize(mint, slot, holder_doc, supply_doc, count_doc):
    supply, issue = mint_supply(supply_doc, mint, slot)
    gaps = [issue] if issue else []
    out = dict(slot=slot, total_supply=supply, funded_accounts_returned=None, observed_owner_count=None,
               token_decimals=supply["decimals"] if supply else None,
               holder_count=None, provider_holder_count=None, gaps=gaps)
    archived = holder_doc is not None and holder_doc["params"]["limit"] == LIMIT
    accounts = None
    if holder_doc is not None:
        accounts = read_accounts(holder_doc["result"], mint, slot, LIMIT if archived else TOP_LIMIT)
        out.update(funded_accounts_returned=len(accounts), observed_owner_count=len({v[0] for v in accounts.values()}))
        if not accounts and (supply is None or int(supply["raw"]) > 0):
            gaps.append("No funded accounts were returned and a zero supply has not been established.")
            accounts = None
    else:
        gaps.append("Alchemy holder receipt unavailable.")

    if archived:
        out["holder_count_source"] = "complete_owner_balances"
        balances = None
        if accounts is not None and len(accounts) < LIMIT:
            balances = Counter()
            for owner, amount in accounts.values():
                balances[owner] += amount
        elif accounts:
            gaps.append("The archived account limit was reached. Owner rankings are incomplete.")
        rank_snapshot(out, balances)
        return out, balances

    out.update(rank_unit="token_account", accounts_complete=accounts is not None and len(accounts) < TOP_LIMIT,
               block_time=None, holder_count_time=None, holder_count_source=None)
    if count_doc is not None:
        point = count_doc["result"]
        cutoff, stamp, count = point["block_time"], point["observation_time"], point["holder_count"]
        if (point["mint"] != mint or point["slot"] != slot or type(cutoff) is not int or cutoff <= 0
                or (stamp is None) != (count is None) or (stamp is not None and
                (type(stamp) is not int or not cutoff - 60 <= stamp <= cutoff or type(count) is not int or count < 0))):
            raise ValueError("Birdeye observation does not match the mint and slot time.")
        out.update(block_time=cutoff, holder_count_time=stamp, holder_count=count, provider_holder_count=count,
                   holder_count_source="Birdeye")
    if out["holder_count"] is None:
        gaps.append("Total holder count is unavailable. Report only the token accounts and owners observed.")
    balances = None if accounts is None else {address: row[1] for address, row in accounts.items()}
    rank_snapshot(out, balances, accounts)
    return out, balances


def percent(balance, supply):
    return float(Decimal(100) * balance / supply) if supply else None


def rank_snapshot(snapshot, owners, accounts=None):
    snapshot.update(top_10=None, top_10_balance_raw=None, top_10_supply_pct=None, top_100=None,
                    top_100_balance_raw=None, top_100_supply_pct=None, top_100_funded_balance_pct=None,
                    concentration=None)
    if owners is None and "returned_holders" not in snapshot:
        return
    if owners is None:
        leaders = [(row["address"], int(row["balance_raw"])) for row in snapshot["returned_holders"]]
        funded = sum(amount for _, amount in leaders)
    else:
        leaders = nsmallest(TOP_LIMIT, owners.items(), key=lambda item: (-item[1], item[0]))
        funded = sum(owners.values())
    total = int(snapshot["total_supply"]["raw"]) if snapshot["total_supply"] else None
    complete = owners is not None and snapshot.get("accounts_complete", True)
    if total is not None and (funded > total or (complete and funded != total)):
        snapshot["gaps"].append("Observed balances do not reconcile to dated supply. Supply shares are unavailable.")
        total = None
    elif total == 0:
        snapshot["gaps"].append("Mint supply is zero. A percentage has no denominator.")
    bands = {}
    for k in CONCENTRATION_BANDS:
        amount = sum(value for _, value in leaders[:k])
        bands[str(k)] = dict(balance_raw=str(amount), supply_pct=percent(amount, total))
    hhi = None
    if complete and funded:
        hhi = float(Decimal(10000 * sum(value ** 2 for value in owners.values())) / funded ** 2)
    snapshot["concentration"] = dict(
        basis="global_rank" if owners is not None else "returned_page",
        rank_unit=snapshot.get("rank_unit", "owner_address"), bands=bands, funded_hhi=hhi,
    )
    if owners is None:
        for row in snapshot["returned_holders"]:
            row["supply_pct"] = percent(int(row["balance_raw"]), total)
        return
    snapshot.update(top_10=[dict(owner=k, balance_raw=str(v)) for k, v in leaders[:10]],
                    top_10_balance_raw=bands["10"]["balance_raw"], top_10_supply_pct=bands["10"]["supply_pct"],
                    top_100=[dict(rank=i, address=k, balance_raw=str(v), supply_pct=percent(v, total))
                             for i, (k, v) in enumerate(leaders, 1)],
                    top_100_balance_raw=bands["100"]["balance_raw"], top_100_supply_pct=bands["100"]["supply_pct"],
                    top_100_funded_balance_pct=percent(int(bands["100"]["balance_raw"]), funded) if complete else None)
    if snapshot["holder_count_source"] == "complete_owner_balances":
        snapshot["holder_count"] = len(owners)
    if accounts is not None:
        for row in snapshot["top_100"]:
            row.update(token_account=row["address"], owner_address=accounts[row["address"]][0])
        snapshot["top_10"] = snapshot["top_100"][:10]


def top_changes(snapshots, old, new):
    first, last = snapshots
    previous = {row["address"]: row["rank"] for row in first["top_100"]}
    current = {row["address"]: row["rank"] for row in last["top_100"]}
    changes = {"entered": [], "exited": [], "retained": []}
    for address in dict.fromkeys([*current, *previous]):
        before, after = previous.get(address), current.get(address)
        group = "entered" if before is None else "exited" if after is None else "retained"
        amount = old.get(address, 0 if first.get("accounts_complete", True) else None)
        ending = new.get(address, 0 if last.get("accounts_complete", True) else None)
        changes[group].append(dict(address=address, reference_rank=before, target_rank=after,
                                   reference_balance_raw=str(amount) if amount is not None else None,
                                   target_balance_raw=str(ending) if ending is not None else None,
                                   balance_change_raw=str(ending - amount) if None not in (amount, ending) else None))
    changes["balance_change_raw"] = str(int(last["top_100_balance_raw"]) - int(first["top_100_balance_raw"]))
    changes["retention_pct"] = percent(len(changes["retained"]), len(previous))
    for field in ("supply_pct", "funded_balance_pct"):
        left, right = first["top_100_" + field], last["top_100_" + field]
        changes[field.removesuffix("_pct") + "_share_change_pp"] = right - left if None not in (left, right) else None
    return changes


def concentration_change(ref, target):
    first, last = ref["concentration"], target["concentration"]
    if first is None or last is None or first["rank_unit"] != last["rank_unit"]:
        return None
    basis = first["basis"]
    if basis != last["basis"]:
        if ref["holder_count_source"] != "GoldRush" or target["holder_count_source"] != "GoldRush":
            return None
        basis = "returned_page"
    bands = {}
    for k, old in first["bands"].items():
        new = last["bands"][k]
        left, right = int(old["balance_raw"]), int(new["balance_raw"])
        share_delta = None
        if old["supply_pct"] is not None and new["supply_pct"] is not None:
            opening, closing = int(ref["total_supply"]["raw"]), int(target["total_supply"]["raw"])
            share_delta = percent(right * opening - left * closing, opening * closing)
        bands[k] = dict(balance_change_raw=str(right - left), supply_share_change_pp=share_delta)
    left, right = first["funded_hhi"], last["funded_hhi"]
    return dict(basis=basis, rank_unit=first["rank_unit"], bands=bands,
                funded_hhi_change=right - left if None not in (left, right) else None)


def ranked_rows(snapshot):
    return snapshot.get("returned_holders", snapshot["top_100"])


def list_balance_change(ref, target, coverage, limit=TOP_LIMIT):
    """Reconcile the change in the sum of the two observed lists' balances."""
    if coverage is None:
        return None
    before, after = ({row["address"]: int(row["balance_raw"]) for row in ranked_rows(snap)[:limit]}
                     for snap in (ref, target))
    totals = {"matched": 0, "appeared": 0, "disappeared": 0}
    counts = dict.fromkeys(totals, 0)
    contributors = []
    for address in before.keys() | after.keys():
        if address not in before:
            group, amount = "appeared", after[address]
        elif address not in after:
            group, amount = "disappeared", -before[address]
        else:
            group, amount = "matched", after[address] - before[address]
        counts[group] += 1
        totals[group] += amount
        if amount:
            contributors.append((address, group, amount))
    largest = nsmallest(5, contributors, key=lambda row: (-abs(row[2]), row[0]))
    return dict(
        basis=coverage["basis"], rank_unit=coverage["rank_unit"], counts=counts,
        contributions_raw={group: str(value) for group, value in totals.items()},
        net_change_raw=str(sum(totals.values())),
        largest_contributions=[dict(address=address, group=group, contribution_raw=str(amount))
                               for address, group, amount in largest],
    )


def holder_delta(first, last):
    if (first["holder_count_source"] != last["holder_count_source"]
            or first["holder_count"] is None or last["holder_count"] is None):
        return None
    if first["holder_count_source"] == "Birdeye" and first["holder_count_time"] >= last["holder_count_time"]:
        return None
    return last["holder_count"] - first["holder_count"]


def fixed_cohort(requests, snapshots, populations, limit, supplements):
    cutoffs = list(requests)
    reference = snapshots[0]
    if reference["concentration"] is None:
        return None
    baseline = ranked_rows(reference)[:limit]
    observations = []
    for cutoff, snap, population in zip(cutoffs[1:], snapshots[1:], populations[1:]):
        coverage = concentration_change(reference, snap)
        current = ranked_rows(snap) if coverage else None
        ranks = {row["address"]: rank for rank, row in enumerate(current or [], 1)}
        balances = population
        if balances is None:
            balances = {row["address"]: int(row["balance_raw"]) for row in current or []}
        complete = coverage and population is not None and snap.get("accounts_complete", True)
        if complete and any(row["address"] in balances and row["address"] not in ranks for row in baseline):
            ranks = {address: rank for rank, address in enumerate(sorted(balances, key=lambda a: (-balances[a], a)), 1)}
        positions = []
        balance_evidence = {}
        counts = dict(increased=0, decreased=0, unchanged=0, unknown=0)
        listed_count = 0
        for opening_rank, row in enumerate(baseline, 1):
            address, opening = row["address"], int(row["balance_raw"])
            rank = ranks.get(address)
            listed = (rank is not None and rank <= limit) if coverage else None
            listed_count += int(bool(listed))
            ending = balances.get(address, 0 if complete else None) if coverage else None
            lookup = None
            if ending is None and coverage:
                params = requests[cutoff]["holders"]["params"]
                lookup = cohort_balance.followup(params, snap, address)
                receipt = supplements.pop(cohort_balance.key(lookup), None) if lookup else None
                if receipt is not None:
                    ending = cohort_balance.amount(receipt, params.get("mint"), TOKEN_PROGRAMS)
                    balance_evidence[address] = receipt.get("result_id")
                    lookup = None
            delta = ending - opening if ending is not None else None
            if delta is None:
                counts["unknown"] += 1
            elif delta == 0:
                counts["unchanged"] += 1
            else:
                counts["increased" if delta > 0 else "decreased"] += 1
            positions.append(dict(address=address, reference_rank=opening_rank, rank=rank, listed=listed,
                                  reference_balance_raw=str(opening), balance_raw=str(ending) if ending is not None else None,
                                  balance_change_raw=str(delta) if delta is not None else None))
            if lookup:
                positions[-1]["balance_request"] = lookup
        observations.append(dict(cutoff=cutoff, basis=coverage["basis"] if coverage else None,
                                 listed=listed_count if coverage else None, balance_counts=counts, positions=positions))
        if balance_evidence:
            observations[-1]["balance_evidence"] = balance_evidence
    return dict(reference_cutoff=cutoffs[0], limit=limit, size=len(baseline),
                rank_unit=reference["concentration"]["rank_unit"], basis=reference["concentration"]["basis"],
                observations=observations)


def trend(cutoffs, snapshots):
    points = []
    runs = {}

    def add_interval(metric, value, basis, start, end):
        series = runs.setdefault(metric, [])
        if value is None:
            return
        direction = "up" if value > 0 else "down" if value < 0 else "flat"
        if series and series[-1]["end"] == start and series[-1]["direction"] == direction and series[-1]["basis"] == basis:
            series[-1].update(end=end, intervals=series[-1]["intervals"] + 1)
        else:
            series.append(dict(start=start, end=end, direction=direction, intervals=1, basis=basis))

    for i, (cutoff, snap) in enumerate(zip(cutoffs, snapshots)):
        points.append(dict(cutoff=cutoff, block=snap.get("slot", snap.get("block_height")),
                           block_time=snap.get("block_time"), holder_count_time=snap.get("holder_count_time"),
                           holder_count_source=snap["holder_count_source"], holder_count=snap["holder_count"],
                           concentration=snap["concentration"], total_supply=snap["total_supply"], gaps=snap["gaps"]))
        if i == 0:
            continue
        previous, start = snapshots[i-1], cutoffs[i-1]
        add_interval("holder_count", holder_delta(previous, snap), snap["holder_count_source"], start, cutoff)
        change = concentration_change(previous, snap)
        for k in (10, 20, 50, 100):
            band = change["bands"][str(k)] if change else {}
            basis = [change["basis"], change["rank_unit"]] if change else None
            amount = band.get("balance_change_raw")
            add_interval(f"top_{k}_balance", int(amount) if amount is not None else None, basis, start, cutoff)
            add_interval(f"top_{k}_supply_share", band.get("supply_share_change_pp"), basis, start, cutoff)
    return dict(points=points, runs=runs)


def analyze(scope, receipts, balance_receipts=()):
    requests = prepare(scope, archived=True)
    snapshots, populations = [], []
    evidence = {}
    if scope["network"] == "solana":
        docs = match_receipts(requests, receipts)
        for slot, calls in requests.items():
            snap, owners = summarize(scope["token"], int(slot), docs.get((slot, "holders")), docs.get((slot, "supply")),
                                     docs.get((slot, "count")))
            snapshots.append(snap)
            populations.append(owners)
            evidence[slot] = {k: docs.get((slot, k), {}).get("result_id") for k in calls}
            if "rank_unit" not in snap or (slot, "count") not in docs:
                evidence[slot].pop("count")
    else:
        pages = {c: evm_holders.HolderPages(calls["holders"]["params"]) for c, calls in requests.items()}
        for doc in receipts:
            params = doc.get("params", {})
            cutoff = str(params.get("block_height", params.get("date")))
            if cutoff not in pages:
                raise ValueError("Unexpected cutoff for this EVM receipt.")
            pages[cutoff].add(doc)
        for cutoff, page_set in pages.items():
            snap, owners = page_set.snapshot()
            rank_snapshot(snap, owners)
            snapshots.append(snap)
            populations.append(owners)
            evidence[cutoff] = dict(sorted(page_set.evidence.items()))
        blocks = [s["block_height"] for s in snapshots if s["block_height"] is not None]
        if any(left >= right for left, right in zip(blocks, blocks[1:])):
            raise ValueError("The cutoffs must resolve to increasing historical blocks.")
    ref, target = snapshots[0], snapshots[-1]
    count_delta = holder_delta(ref, target)
    change = dict(holder_count=count_delta, holder_count_growth_pct=None, entered=None, exited=None, retained=None,
                  top_10_share_change_pp=None, top_100=None,
                  concentration=concentration_change(ref, target), returned_page_membership=None)
    findings = []
    old, new = populations[0], populations[-1]
    comparable = ref.get("rank_unit") == target.get("rank_unit")
    if (ref["holder_count_source"] == target["holder_count_source"]
            and ref["holder_count"] is not None and target["holder_count"] is not None):
        if count_delta is not None:
            change["holder_count_growth_pct"] = percent(count_delta, ref["holder_count"])
            source = ref["holder_count_source"]
            label = "Funded owner addresses" if source == "complete_owner_balances" else f"{source} holder counts"
            findings.append(f"{label} went from {ref['holder_count']:,} to {target['holder_count']:,} ({count_delta:+d}).")
        else:
            findings.append("The cutoffs lack two increasing Birdeye chart timestamps for a holder-count comparison.")
    if "rank_unit" not in ref and "rank_unit" not in target and old is not None and new is not None:
        retained = sum(address in new for address in old)
        change.update(entered=len(new) - retained, exited=len(old) - retained, retained=retained)
    shares = [s["top_10_supply_pct"] for s in (ref, target)]
    if comparable and all(v is not None for v in shares):
        delta = shares[1] - shares[0]
        change["top_10_share_change_pp"] = delta
        unit = "token accounts" if "rank_unit" in ref else "owners"
        findings.append(f"The ten largest {unit} held {shares[0]:.4f}% and {shares[1]:.4f}% of mint supply ({delta:+.4f} percentage points).")
    if comparable and old is not None and new is not None:
        changes = top_changes((ref, target), old, new)
        change["top_100"] = changes
        findings.append(f"The top 100 retained {len(changes['retained'])} addresses, with {len(changes['entered'])} entering and {len(changes['exited'])} leaving.")
    attribution = list_balance_change(ref, target, change["concentration"])
    change["list_balance_change"] = attribution
    if attribution and attribution["basis"] == "returned_page":
        counts = attribution["counts"]
        change["returned_page_membership"] = dict(
            **counts, matched_balance_change_raw=attribution["contributions_raw"]["matched"] if counts["matched"] else None,
        )
        findings.append(f"The GoldRush pages had {counts['matched']} addresses in common, "
                        f"with {counts['appeared']} appearing and {counts['disappeared']} disappearing.")
        share = change["concentration"]["bands"]["100"]["supply_share_change_pp"]
        if share is not None:
            findings.append(f"The returned addresses' combined share of supply changed by {share:+.4f} percentage points.")
    cutoffs = list(requests)
    limit = scope.get("focus_top", TOP_LIMIT)
    if limit != TOP_LIMIT:
        change["focus_list_balance_change"] = list_balance_change(ref, target, change["concentration"], limit)
    supplements = {}
    for doc in balance_receipts:
        key = cohort_balance.key(doc)
        if key in supplements:
            raise ValueError("Duplicate targeted balance receipt.")
        supplements[key] = doc
    cohort = fixed_cohort(requests, snapshots, populations, limit, supplements)
    if supplements:
        raise ValueError("Unexpected targeted balance receipt for this cohort or cutoff.")
    report = dict(analysis_scope=scope, reference=ref, target=target, change=change, findings=findings, evidence=evidence,
                  fixed_cohort=cohort)
    if len(cutoffs) > 2:
        report["trend"] = trend(cutoffs, snapshots)
    return report


def brief(report):
    if report["fixed_cohort"] is not None:
        for obs in report["fixed_cohort"]["observations"]:
            obs.pop("positions")
    for snapshot in (report["reference"], report["target"]):
        if "returned_holders" in snapshot:
            snapshot["returned_holder_count"] = len(snapshot.pop("returned_holders"))
        leaders = snapshot.pop("top_100")
        snapshot["top_100_count"] = len(leaders) if leaders is not None else None
        snapshot.pop("top_10")
    changes = report["change"]["top_100"]
    if changes is not None:
        groups = {k: changes.pop(k) for k in ("entered", "exited", "retained")}
        changes.update({k: len(v) for k, v in groups.items()})
        changes["largest_position_changes"] = nsmallest(
            5, (r for r in chain.from_iterable(groups.values()) if r["balance_change_raw"] is not None),
            key=lambda r: (-abs(int(r["balance_change_raw"])), r["address"]))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True, type=json.loads)
    parser.add_argument("--summary", action="store_true")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--page-number", type=int, default=0)
    parser.add_argument("--receipt-ids", type=json.loads, default=[])
    parser.add_argument("primary", nargs="?")
    parser.add_argument("--receipt", action="append", default=[])
    parser.add_argument("--balance-receipt", action="append", default=[])
    parser.add_argument("--balance-receipt-ids", type=json.loads, default=[])
    args = parser.parse_args()
    if args.prepare and not (args.primary or args.receipt or args.receipt_ids or args.balance_receipt
                             or args.balance_receipt_ids or args.summary):
        try:
            output = prepare(args.scope, args.page_number)
        except ValueError as exc:
            parser.error(str(exc))
    elif args.primary and not args.prepare and not args.page_number:
        directory = data_directory(args.primary)
        receipts = chain((read_input(args.primary),), (read_input(v, directory) for v in chain(args.receipt, args.receipt_ids)))
        balance_ids = chain(args.balance_receipt, args.balance_receipt_ids)
        output = analyze(args.scope, receipts, (read_input(v, directory) for v in balance_ids))
        if args.summary:
            output = brief(output)
    else:
        parser.error("Choose --prepare or pass the saved source receipts.")
    print(json.dumps(output, allow_nan=False))

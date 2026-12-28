"""Rank market categories and test the breadth of a selected category."""
import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from statistics import median

BOARD = "market.categories.markets"
COINS = "market.coins.markets"
BASE = ("performance", "volume", "turnover")
PAIR = ("growth", "rotation", "emerging")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def utc(value):
    require(isinstance(value, str), "Missing receipt time")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(dt.utcoffset() is not None, "Timezone required")
    return dt.astimezone(timezone.utc)


def read(value, directory=None):
    if value.startswith("{"):
        doc = json.loads(value)
        require(doc.get("result_id") is None, "Inline input cannot claim a receipt ID")
        return doc
    if directory is not None:
        require(re.fullmatch("[a-f0-9]{32}", value), "Use a saved result ID")
        path = directory / (value + ".json")
    else:
        path = Path(value)
    doc = json.loads(path.read_bytes())
    require(doc["result_id"] == path.stem, "Receipt identity mismatch")
    return doc


def number(value, signed=False):
    if type(value) in (int, float) and math.isfinite(value) and (signed or value >= 0):
        return value
    return None


def receipt(doc, dataset):
    require(doc["dataset_id"].removeprefix("data:") == dataset, "Wrong dataset")
    require(not any(doc.get(k) or doc["result"].get(k) for k in
                    ("truncated", "partial", "has_more", "error")), "Incomplete receipt")
    observed = doc["result"].get("pool", {}).get("observed_at") if dataset == BOARD else None
    at = utc(observed or doc.get("queried_at") or doc.get("saved_at") or doc.get("observed_at"))
    key = "categories" if dataset == BOARD else "coins"
    items = doc["result"][key]
    require(isinstance(items, list), "Missing rows")
    unique, excluded, seen = {}, [], set()
    missing, invalid = [], []
    for pos, item in enumerate(items, 1):
        uid = item["id"]
        require(isinstance(uid, str) and uid.strip() and uid not in seen, "Missing or duplicate ID")
        seen.add(uid)
        stamp = item.get("updated_at" if key == "categories" else "last_updated")
        if stamp is None or stamp == "":
            missing.append(uid)
        else:
            try:
                age = (at-utc(stamp)).total_seconds()
            except (ValueError, OverflowError):
                invalid.append(uid)
                excluded.append(uid)
                continue
        if stamp and not -300 <= age <= 3600:
            excluded.append(uid)
            continue
        unique[uid] = (pos, item)
    meta = dict(result_id=doc.get("result_id"), dataset=dataset, time=at.isoformat(),
                params=doc["params"], count=len(items), excluded_time=excluded, missing_time=missing, invalid_time=invalid)
    return at, unique, meta


def board(doc):
    at, items, meta = receipt(doc, BOARD)
    params = dict(doc["params"])
    require(params.pop("order", "market_cap_desc") == "market_cap_desc", "Unexpected provider order")
    if "pool" in doc["result"]:
        require(params == {"view":"volume_top100"}, "Use the volume_top100 view")
        pool = doc["result"]["pool"]
    else:
        # Earlier projected receipts kept pool metadata beside the payload.
        require(not params, "Use default global categories")
        pool = doc.get("pool", {})
    require(pool.get("policy")=="usd-volume-24h-desc-id-asc-100-fresh-v1" and
            pool.get("selected")==len(items)==meta["count"]==min(100,pool.get("eligible",-1))
            and not meta["missing_time"], "Expected a fresh volume Top 100 receipt")
    meta["pool"]=pool
    meta["provenance"]=doc.get("provenance")
    rows = {}
    for uid, (pos, x) in items.items():
        cap, vol = number(x.get("market_cap")), number(x.get("volume_24h"))
        require(vol is not None, "Invalid USD volume")
        change = number(x.get("market_cap_change_24h"), True)
        rows[uid] = dict(id=uid, name=x.get("name") or uid, position=pos, updated=x.get("updated_at"),
                         cap_usd=cap, volume=vol, performance=change,
                         turnover=None, turnover_raw_pct=ratio(vol,cap),
                         turnover_status="unverified" if cap else "unavailable",
                         turnover_reasons=["members_not_checked"] if cap else ["missing_or_nonpositive_cap"])
        rows[uid]["turnover_check"] = (None if not cap else
            "volume_exceeds_cap" if vol>cap else None)
    require(list(rows)==sorted(rows,key=lambda i:(-rows[i]["volume"],i)), "Invalid pool order")
    return at, rows, meta


def ranks(rows, ids, key):
    ordered = sorted(ids, key=lambda i: (-rows[i][key], i))
    rank = {}
    for n, i in enumerate(ordered, 1):
        rank.setdefault(rows[i][key], n)
    return {i:rank[rows[i][key]] for i in ordered}


def compare(now, rows, previous, mode, current_meta):
    before, old, meta = board(previous)
    common = rows.keys() & old.keys()
    matched, skipped, durations = [], {}, {}
    for i in sorted(common):
        x, y = rows[i], old[i]
        reason = None
        if not x["updated"] or not y["updated"]:
            reason = "missing_source_time"
        else:
            elapsed = (utc(x["updated"])-utc(y["updated"])).total_seconds()
            x["timing"] = dict(previous_updated=y["updated"], source_seconds=elapsed)
            if elapsed <= 0:
                reason = "same_source" if elapsed == 0 else "older_source"
            else:
                x["timing"].update(overlap_seconds=max(0,86400-elapsed),
                                   gap_seconds=max(0,elapsed-86400))
                if mode == "nonoverlap" and elapsed < 86400:
                    reason = "overlapping_windows"
        if before >= now and not reason:
            reason = "unordered_receipts"
        if reason:
            skipped.setdefault(reason, []).append(i)
            continue
        durations[elapsed] = durations.get(elapsed, 0) + 1
        x["prior"] = y
        if y["volume"] and x["volume"] is not None:
            x["growth"] = 100*(x["volume"]-y["volume"])/y["volume"]
        if x["performance"] is not None and y["performance"] is not None:
            matched.append(i)
    a, b = (ranks(table, matched, "performance") for table in (old, rows))
    for i in matched:
        x = rows[i]
        x.update(old_rank=a[i], new_rank=b[i])
        if len(matched) >= 2:
            x["rotation"] = a[i]-b[i]
            if x["performance"] > 0 and x.get("growth", 0)>0 and b[i] <= len(matched)//2 < a[i]:
                x["emerging"] = x["rotation"]
    return dict(source=meta, mode=mode, common_ids=sorted(common), matched_performance=len(matched),
                excluded=skipped, comparable=sum(durations.values()),
                intervals=[dict(source_seconds=t, overlap_seconds=max(0,86400-t),
                                gap_seconds=max(0,t-86400), count=n)
                           for t,n in sorted(durations.items())],
                new_ids=sorted(rows.keys()-old.keys()-set(meta["excluded_time"])),
                absent_ids=sorted(old.keys()-rows.keys()-set(current_meta["excluded_time"])),
                receipt_seconds=(now-before).total_seconds())


def total(values):
    known = [x for x in values if x is not None]
    return math.fsum(known) if known else None


def ratio(a, b):
    return 100*a/b if a is not None and b is not None and b>0 else None


def difference(a, b):
    return a-b if a is not None and b is not None else None


def equal(a,b):
    # Allow only floating-point roundoff. Never infer economic materiality.
    return a is not None and b is not None and abs(a-b)<=8*max(math.ulp(a),math.ulp(b))


def scope_audit(coins, cap, vol, evidence=None):
    """Keep provider-confirmed scope independent of rank and arithmetic agreement."""
    evidence = evidence or {}
    result = {}
    for metric, board_value in (("cap", cap), ("volume", vol)):
        def summarize(ids):
            values = [coins[i][metric] for i in ids]
            amount = total(values)
            return dict(count=len(values), known=sum(v is not None for v in values),
                        usd=amount, observed_pct=ratio(amount,board_value),
                        gap_usd=difference(amount,board_value))
        groups = {"included":[], "excluded":[], "unknown":[]}
        ranks = {"ranked":[], "null_rank":[], "missing_or_invalid_rank":[]}
        for i,x in coins.items():
            proof=evidence.get(metric,{}).get(i,{})
            status=proof.get("status") if proof.get("source") else None
            groups[status if status in ("included","excluded") else "unknown"].append(i)
            ranks[x["rank_group"]].append(i)
        result[metric]=dict(board_usd=board_value, all_observed=summarize(coins),
            by_scope={k:summarize(v) for k,v in groups.items()},
            by_rank={k:summarize(v) for k,v in ranks.items()},
            matching_scope=bool(coins) and len(groups["included"])==len(coins))
    return result


def members(now, rows, docs):
    from collections import Counter
    sources, seen, buckets = [], {}, {}
    counts = Counter(dict(received=0, missing_id=0, duplicates=0, missing_time=0,
                          invalid_time=0, stale=0, future=0))
    for page, doc in enumerate(docs, 1):
        p = dict(doc["params"])
        for name, default in (("sparkline",False), ("locale","en"), ("include_rehypothecated",False)):
            require(p.pop(name, default) == default, "Nondefault member options")
        if page == 1:
            category = p.get("category")
            require(category in rows, "Outside current pool")
            row = rows[category]
            stamp = utc(row["updated"])
        require(p == dict(vs_currency="usd",category=category,order="market_cap_desc",
                          per_page=250,page=page), "Wrong scope or page")
        # Resolve identities before freshness checks, including across page boundaries.
        original = doc["result"]["coins"]
        require(isinstance(original,list) and len(original)<=250, "Invalid page")
        require(page == len(docs) or len(original)==250, "Page after end")
        counts["received"] += len(original)
        clean = []
        for pos,x in enumerate(original,1):
            uid=x.get("id")
            if not isinstance(uid,str) or not uid.strip() or uid.strip()!=uid:
                counts["missing_id"]+=1
                continue
            if uid in seen:
                require(seen[uid]==x, "Conflicting duplicate member ID")
                counts["duplicates"]+=1
                continue
            seen[uid]=x
            clean.append(dict(x,_position=pos))
        at, items, meta = receipt(dict(doc,result=dict(doc["result"],coins=clean)), COINS)
        require(abs((now-at).total_seconds())<=3600, "Member receipt outside board tolerance")
        meta.update(count=len(original),unique=len(clean))
        meta["provenance"]=doc.get("provenance")
        sources.append(meta)
        counts["missing_time"] += len(meta["missing_time"])
        counts["invalid_time"] += len(meta["invalid_time"])
        for i in meta["excluded_time"]:
            if i not in meta["invalid_time"]:
                counts["future" if utc(seen[i]["last_updated"])>at else "stale"]+=1
        for uid, (_, x) in items.items():
            if uid in meta["missing_time"]:
                continue
            when=utc(x["last_updated"])
            rank=x.get("market_cap_rank")
            rank_group=("ranked" if type(rank) is int and rank>0 else "null_rank"
                        if "market_cap_rank" in x and rank is None else "missing_or_invalid_rank")
            buckets.setdefault(when,{})[uid]=dict(page=page,position=x["_position"],rank_group=rank_group,
                updated=x["last_updated"],cap=number(x.get("market_cap")),
                volume=number(x.get("total_volume")),
                price_pct=number(x.get("price_change_percentage_24h"),True),
                delta_usd=number(x.get("market_cap_change_24h"),True))
    # Prefer the board timestamp. Otherwise report one coherent sample only.
    when = stamp if stamp in buckets else max(buckets,key=lambda t:(len(buckets[t]),t),default=None)
    coins = buckets.get(when,{})
    offset = (when-stamp).total_seconds() if when is not None else None
    aligned = offset == 0
    timing = dict(member_minus_board_seconds=offset,
        rolling_overlap_seconds=max(0,86400-abs(offset)) if offset is not None else None,
        comparability="same_instant" if aligned else "different_updates" if when else "unknown",
        limitation="Window overlap alone cannot establish identical membership or valuation times.")
    n=len(coins)
    counts.update(dict(unique=len(seen),fresh=sum(map(len,buckets.values())),sample=n))
    counts["other_time"]=counts["fresh"]-n
    for key in ("cap","volume","price_pct","delta_usd"):
        counts["missing_"+key]=sum(x[key] is None for x in coins.values())
    counts["zero_cap"]=sum(x["cap"]==0 for x in coins.values())
    moves=[x["price_pct"] for x in coins.values() if x["price_pct"] is not None]
    changes={i:x["delta_usd"] for i,x in coins.items() if x["cap"] and x["delta_usd"] is not None}
    counts.update(dict(priced=len(moves),valued=len(changes)))
    leaders=sorted((i for i,v in changes.items() if v>0),key=lambda i:(-changes[i],i))
    gross=total(max(v,0) for v in changes.values())
    net=total(changes.values())
    cap,vol=row["cap_usd"],row["volume"]
    perf=row["performance"]
    implied=cap*perf/(100+perf) if cap and perf is not None and perf>-100 else None
    mcap=total(x["cap"] for x in coins.values())
    mvol=total(x["volume"] for x in coins.values())
    comparable=[x for x in coins.values() if x["cap"] and x["volume"] is not None]
    paired_cap=total(x["cap"] for x in comparable)
    paired_vol=total(x["volume"] for x in comparable)
    # This ratio only describes the observed pairs. Never divide a sample
    # numerator by a board denominator or promote the sample into board ranks.
    sample_turnover = dict(count=len(comparable), cap_usd=paired_cap, volume_usd=paired_vol,
                           pct=ratio(paired_vol, paired_cap),
                           updated=when.isoformat() if comparable else None)
    unbacked=total(x["volume"] for x in coins.values() if not x["cap"])
    delta_cap=total(coins[i]["cap"] for i in changes)
    more=len(original)==250
    # A short first page ends the feed too. Membership is a separate question.
    pagination = "open" if more else "end_observed"
    complete = not more and n == counts["received"] and n > 0
    # Neither L5 coin ranks nor category totals certify per-asset membership.
    evidence={}
    for d in docs:
        for metric,proofs in d.get("scope_evidence",{}).items():
            if metric in ("cap","volume"):
                evidence.setdefault(metric,{}).update(proofs)
    audit=scope_audit(coins,cap,vol,evidence)
    cap_match=audit["cap"]["matching_scope"]
    vol_match=audit["volume"]["matching_scope"]
    # Keep gaps visible as diagnostics. Only assert a conflict when the
    # corresponding field's scope, time and observations support comparison.
    same_cap = aligned and cap_match
    same_volume = aligned and vol_match
    cap_gap = cap is not None and same_cap and complete and not counts["missing_cap"] and not equal(mcap, cap)
    volume_gap = same_volume and complete and not counts["missing_volume"] and not equal(mvol, vol)
    reasons = [label for label, applies in (
        ("missing_or_nonpositive_cap", not cap),
        ("open", more),
        ("excluded_or_duplicate_members", n != counts["received"]),
        ("no_matching_source_time", not aligned),
        ("incomplete_cap_volume_pairs", len(comparable) != n),
        ("volume_without_positive_cap", unbacked),
        ("cap_scope_unconfirmed", not cap_match),
        ("volume_scope_unconfirmed", not vol_match),
        ("cap_not_reconciled", cap_gap),
        ("volume_not_reconciled", volume_gap),
    ) if applies]
    if row["turnover_raw_pct"] is None:
        turnover_status = "unavailable"
    elif cap_gap or volume_gap or (same_cap and same_volume and unbacked):
        turnover_status = "inconsistent"
    elif not reasons and complete:
        turnover_status = "verified"
    else:
        turnover_status = "unverified"
    row.update(member_timing=timing, turnover_status=turnover_status,
               turnover_reasons=reasons,
               turnover=row["turnover_raw_pct"] if turnover_status=="verified" else None)
    reconciled=cap_match and complete and aligned and equal(mcap,cap) and len(changes)==n and equal(net,implied)
    quality=dict(scope_audit=audit,source_fields=dict(cap="market_cap",volume="total_volume",price="price_change_percentage_24h",change="market_cap_change_24h"),scope="category USD / 24h",board_time=row["updated"],
        sample_time=when.isoformat() if when else None,aligned=aligned,timing=timing,
        pagination=pagination,pages=len(docs),counts=dict(counts),
        coverage="complete" if turnover_status=="verified" else "partial" if n else "unknown",
        turnover_status=turnover_status,turnover_reasons=row["turnover_reasons"],
        attribution="reconciled" if reconciled else "sample_only" if changes else "unavailable",
        attribution_reasons=[] if reconciled else [k for k,v in (
            ("cap_scope_unconfirmed",not cap_match),("partial_membership",not complete),("time_mismatch",not aligned),
            ("missing_contributions",len(changes)!=n),("cap_not_reconciled",cap_gap),
            ("unknown_board_change",implied is None),("change_not_reconciled",same_cap and complete and len(changes)==n and implied is not None and not equal(net,implied))) if v],
        breadth="unavailable" if not moves else "reconciled" if cap_match and complete and aligned and len(moves)==n and equal(mcap,cap) else "sample_only",
        paired_count=len(comparable),cap_coverage_pct=ratio(paired_cap,cap) if cap_match and vol_match and aligned else None,
        volume_coverage_pct=ratio(paired_vol,vol) if cap_match and vol_match and aligned else None,
        contribution_cap_coverage_pct=ratio(delta_cap,cap) if cap_match and aligned else None,
        observed_cap_usd=mcap,observed_volume_usd=mvol,board_cap_usd=cap,board_volume_usd=vol,
        cap_gap_usd=difference(mcap,cap),volume_gap_usd=difference(mvol,vol),
        unbacked_volume_usd=unbacked,unbacked_share_pct=ratio(unbacked,mvol),
        implied_board_change_usd=implied,change_gap_usd=difference(net,implied),
        gap_scope="same_timestamp" if aligned else "diagnostic_only")
    return dict(category=category,sample_turnover=sample_turnover, sources=sources,quality=quality,more_possible=more,coins=coins,
        priced=len(moves),advancing=sum(v>0 for v in moves),breadth_pct=ratio(sum(v>0 for v in moves),len(moves)),
        median_price_pct=median(moves) if moves else None,valued=len(changes),net_usd=net,positive_usd=gross,
        positive_leaders=leaders,leader_share_pct=ratio(changes[leaders[0]],gross) if leaders else None,
        net_without_leader_usd=net-changes[leaders[0]] if leaders else None)


def screen(current, previous=None, pages=(), method="all", limit=100, min_cap=0, mode="rolling"):
    require(mode in ("rolling", "nonoverlap"), "Unknown comparison mode")
    require(method in (*BASE,*PAIR,"members","all") and limit>0 and number(min_cap) is not None,
            "Invalid options")
    now, rows, source = board(current)
    out = dict(source=source, volume_order=list(rows), rows=rows, screens={}, min_cap_usd=min_cap, limit=limit)
    if previous is not None:
        out["comparison"] = compare(now, rows, previous, mode, source)
    if pages:
        require(all(d.get("provenance")==current.get("provenance") for d in pages), "Source mismatch")
        out["members"] = members(now, rows, pages)
    require(method!="members" or pages, "Member receipts required")
    if method=="members":
        return out
    for key in (*BASE,*PAIR):
        if method not in ("all", key):
            continue
        if key in PAIR and previous is None:
            out["screens"][key] = dict(status="needs_baseline")
            continue
        if key in PAIR and not out["comparison"]["comparable"]:
            out["screens"][key] = dict(status="no_comparable_updates")
            continue
        eligible = [i for i,x in rows.items() if x.get(key) is not None and
                    (not min_cap or (x["cap_usd"] or 0)>=min_cap)]
        ordered = ranks(rows, eligible, key)
        selected = [i for i,n in ordered.items() if n<=limit]
        status = "ok" if selected else "insufficient_data"
        if key=="emerging" and not selected and any(
                x.get("rotation") is not None and x.get("growth") is not None and
                (not min_cap or (x["cap_usd"] or 0)>=min_cap) for x in rows.values()):
            status = "no_match"
        result = dict(status=status, eligible=len(eligible), top=selected, ranks=ordered)
        if key=="turnover":
            # Keep the verified contract intact. Raw ranks are investigative only.
            raw = ranks(rows, [i for i,x in rows.items() if x["turnover_raw_pct"] is not None
                              and x["cap_usd"]>=min_cap], "turnover_raw_pct")
            result["scope"]="verified_only"
            result["raw"]=dict(scope="investigation_only",eligible=len(raw),ranks=raw,
                top=[i for i,n in raw.items() if n<=limit],
                statuses={i:rows[i]["turnover_status"] for i in raw},
                limitation="Review coverage, timestamps and row reasons before interpreting. A high ratio alone establishes neither error nor opportunity.")
            result["inconsistent_ids"]=[i for i in raw if rows[i]["turnover_status"]=="inconsistent"]
            result["review_ids"]=result["inconsistent_ids"]+[i for i in raw if rows[i]["turnover_status"]=="unverified"]
            if not selected and raw:
                result["status"]="raw_only"
        if key in ("growth","rotation"):
            down = sorted((i for i in ordered if rows[i][key]<0),key=lambda i:(rows[i][key],i))
            result["declines"] = [i for i in down if rows[i][key]<=rows[down[min(limit,len(down))-1]][key]]
            result["top"] = [i for i in selected if rows[i][key]>0]
        out["screens"][key] = result
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("board")
    p.add_argument("--mode", choices=["rolling","nonoverlap"], default="rolling")
    p.add_argument("--previous")
    p.add_argument("--members",action="append",default=[])
    p.add_argument("--method",default="all")
    p.add_argument("--limit",type=int,default=100)
    p.add_argument("--min-cap",type=float,default=0)
    a = p.parse_args()
    folder = Path("/data") if a.board.startswith("{") else Path(a.board).parent
    report = screen(read(a.board),read(a.previous,folder) if a.previous else None,
                    [read(v,folder) for v in a.members],a.method,a.limit,a.min_cap,a.mode)
    print(json.dumps(report,allow_nan=False,separators=(",",":")))


if __name__ == "__main__":
    main()

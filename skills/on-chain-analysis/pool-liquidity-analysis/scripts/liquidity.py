"""Compare two historical Uniswap pool states and account for observed liquidity flows."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal as D, getcontext
import json

from pool_events import decode, evm_address, flows, parse_log, signed, topic_value, words
from pool_requests import ZERO, address, log_request, normalize, prepare
from skill_inputs import data_directory, read_input

getcontext().prec = 100
Q96 = D(2**96)


def key(dataset, params):
    return dataset, json.dumps(params, sort_keys=True, separators=(",", ":"))


def match(s, plan, receipts, lp_only=False):
    expected = {}
    for label, q in plan.items():
        if label != "events":
            expected.setdefault(key(q["dataset_id"], q["params"]), []).append(label)
    docs, chunks = {}, []
    for doc in receipts:
        ds, pa = doc.get("dataset_id"), doc["params"]
        labels = expected.get(key(ds, pa))
        if labels:
            for label in labels:
                if label in docs and (len(labels) == 1 or docs[label]["result"] != doc["result"]):
                    raise ValueError("Duplicate or conflicting state receipt.")
                docs[label] = doc
            continue
        f = pa.get("filter", {})
        if "events" not in plan or ds != plan["events"]["dataset_id"] or not {"fromBlock","toBlock"} <= f.keys():
            raise ValueError("Unexpected receipt for this pool or cutoff.")
        lo, hi = int(f["fromBlock"],16), int(f["toBlock"],16)
        q = log_request(s, lo, hi, lp_only=lp_only)
        if pa != q["params"]:
            raise ValueError("Log contract, topics or pool ID differ from the request.")
        chunks.append((lo, hi, doc, q))
    chunks.sort(key=lambda x: x[0])
    return docs, chunks


def returned(doc, count):
    if not doc:
        return None
    row, = doc["result"]["calls"]
    data = row["return_data"]
    return None if data == "0x" else words(data, count)


def identity(s, doc, q):
    if s["version"] != "v4":
        value = returned(doc, 1)
        if value and evm_address(value[0]) != s["pool"]:
            raise ValueError("The canonical factory returned a different pool for this pair and fee.")
        return bool(value)
    if not doc:
        return False
    rows = doc["result"]["logs"]
    if not rows:
        return False
    row, = rows
    _, topics = parse_log(row["log"], q)
    if len(topics) != 4:
        raise ValueError("Malformed Initialize event.")
    fee, spacing, hooks, _, _ = words(row["log"]["data"], 5)
    if ([evm_address(topic_value(t)) for t in topics[2:]] != [s["token0"], s["token1"]]
            or (fee, signed(spacing), evm_address(hooks)) != (s["fee"], s["tick_spacing"], s["hooks"])):
        raise ValueError("The v4 pool key disagrees with its Initialize event.")
    return True


def amount(raw, decimals):
    return None if raw is None or decimals is None else D(raw).scaleb(-decimals)


def scalar(values):
    return values[0] if values is not None else None


def tick_root(tick):
    return D("1.0001") ** (D(tick)/2)


def band(sqrt, tick, spacing, liquidity, decimals):
    if not 0 < spacing <= 32767 or not -887272 <= tick <= 887272 or not 0 < sqrt < 2**160 or liquidity >= 2**128:
        raise ValueError("Invalid concentrated-liquidity state.")
    lower = max(-887272, tick//spacing*spacing)
    upper = min(887272, (tick//spacing+1)*spacing)
    p = D(sqrt)/Q96
    # TickMath rounds the encoded boundary. Clamp sub-atomic differences at an exact tick.
    left, right = tick_root(lower), tick_root(upper)
    if p < left*(1-D("1e-9")) or p > right*(1+D("1e-9")):
        raise ValueError("The price falls outside its tick-spacing interval.")
    x = max(D(0), D(liquidity)*(1/left-1/p))
    y = max(D(0), D(liquidity)*(right-p))
    return dict(tick=tick, tick_spacing=spacing, sqrt_price_x96=str(sqrt), active_liquidity=str(liquidity),
                lower_tick=lower, upper_tick=upper, token0_input_to_lower=amount(x,decimals[0]),
                token1_input_to_upper=amount(y,decimals[1]))


def snapshot(s, label, docs):
    block = s[label+"_block"]
    v = s["version"]
    def read(name, count=1):
        return returned(docs.get(label+"."+name), count)
    header = docs.get(label+".header")
    stamp, block_hash, parent_number = None, None, None
    if header and header["result"]["blocks"]:
        record, = header["result"]["blocks"]
        h = record["block"]
        if h is not None:
            if int(h["number"],16) != block:
                raise ValueError("Unexpected cutoff block header.")
            stamp, block_hash = int(h["timestamp"],16), address(h["hash"],32)
            if h.get("l1BlockNumber") is not None:
                parent_number = int(h["l1BlockNumber"],16)
    decimals, prices, price_times = [], [], []
    for i, token in enumerate((s["token0"],s["token1"])):
        d = 18 if token == ZERO else scalar(read(f"decimals{i}"))
        if d is not None and d > 255:
            raise ValueError("Invalid token decimals.")
        decimals.append(d)
        price, updated = None, None
        feed = s["usd_feeds"].get(token)
        if feed:
            rd, fd = read(f"price{i}",5), scalar(read(f"price_decimals{i}"))
            if rd and fd is not None and fd <= 255 and stamp and rd[0] > 0 and rd[4] >= rd[0] and signed(rd[1]) > 0:
                updated = rd[3]
                if updated > 0 and 0 <= stamp-updated <= feed["max_age_seconds"]:
                    price = amount(rd[1], fd)
        prices.append(price)
        price_times.append(updated)
    active, custom = None, None
    if v == "v2":
        raw = read("reserves",3)
        balances = raw[:2] if raw else [None,None]
        basis = "pair reserves"
    else:
        if v == "v3":
            balances = [scalar(read("balance0")), scalar(read("balance1"))]
            basis = "pool ERC-20 custody balances including uncollected fees"
            spacing = scalar(read("spacing"))
            slot = read("slot",7)
        else:
            lens = read("reserves",14)
            lens_block = parent_number if s["network"] == "arbitrum" else block
            if lens and lens_block is not None and lens[9] != lens_block:
                raise ValueError("ReservesLens returned a different block.")
            balances = lens[:2] if lens else [None,None]
            basis = "fee-excluded core principal, excluding hook-held assets"
            custom = bool(lens[12]) if lens else bool(int(s["hooks"],16) & 15)
            spacing, slot = s["tick_spacing"], read("slot",4)
        liq = scalar(read("liquidity"))
        if v == "v4" and lens:
            if (slot and slot[:2] != lens[6:8]) or (liq is not None and liq != lens[8]):
                raise ValueError("StateView and ReservesLens disagree.")
            slot, liq = lens[6:8], lens[8]
        if slot and slot[0] and liq is not None and spacing is not None:
            active = band(slot[0],signed(slot[1]),spacing,liq,decimals)
    units = [amount(n,d) for n,d in zip(balances,decimals)]
    tvl = sum(n*p for n,p in zip(units,prices)) if None not in (*units,*prices) else None
    return dict(block=block, block_hash=block_hash, timestamp=stamp,
                utc=datetime.fromtimestamp(stamp,timezone.utc).isoformat() if stamp else None,
                basis=basis, decimals=decimals, balances_raw=[str(n) if n is not None else None for n in balances],
                balances=units, usd_prices=prices, oracle_updated_at=price_times, value_usd=tvl,
                near_price=active, hook_custom_accounting=custom)


def v4_principal(events, opening):
    """Continuous core amounts implied by each range at its modification price, before rounding."""
    price = D(opening["sqrt_price_x96"])/Q96 if opening else None
    added, removed = [D(0),D(0)], [D(0),D(0)]
    for e in events:
        if e["kind"] == "Swap":
            price = D(e["sqrt_price_x96"])/Q96
            continue
        if price is None:
            return None
        if not -887272 <= e["lower"] < e["upper"] <= 887272:
            raise ValueError("Invalid modified tick range.")
        left, right = tick_root(e["lower"]), tick_root(e["upper"])
        mid = min(right, max(left,price))
        change = int(e["liquidity_delta"])
        totals = added if change > 0 else removed
        totals[0] += abs(change)*(1/mid-1/right)
        totals[1] += abs(change)*(mid-left)
    return dict(added_raw_estimate=added, removed_raw_estimate=removed,
                net_raw_estimate=[a-r for a,r in zip(added,removed)])


def read_events(s, chunks, target_hash=None):
    events, seen, hashes = [], set(), {}
    missing = []
    if target_hash:
        hashes[s["target_block"]] = target_hash
    next_block = s["reference_block"]+1
    for lo,hi,doc,q in chunks:
        if lo < next_block:
            raise ValueError("Overlapping event ranges.")
        if lo > next_block:
            missing.append([next_block,lo-1])
        for row in doc["result"]["logs"]:
            e = decode(s["version"],row["log"],q)
            pos = (e["block"],e["index"])
            if pos in seen or hashes.setdefault(e["block"],e["block_hash"]) != e["block_hash"]:
                raise ValueError("Duplicate log position or conflicting block hash.")
            seen.add(pos)
            events.append(e)
        next_block = hi+1
    if next_block <= s["target_block"]:
        missing.append([next_block,s["target_block"]])
    events.sort(key=lambda e:(e["block"],e["index"]))
    return events, missing


def observed_lp(version, events):
    observed = flows(version, events)
    return {key: value for key, value in observed.items() if key in (
        "counts", "position_events", "gross_add_raw", "gross_remove_raw",
        "net_lp_principal_raw", "net_lp_cash_raw", "collected_raw")}


def lp_analysis(s, receipts):
    plan = {"events": log_request(s, s["reference_block"]+1, s["target_block"], lp_only=True)}
    _, chunks = match(s, plan, receipts, lp_only=True)
    events, missing = read_events(s, chunks)
    return dict(scope=s, identity_basis="Pool and protocol supplied by Research",
                complete=not missing, missing_log_ranges=missing, observed=observed_lp(s["version"], events) if chunks else None,
                evidence=[[a,b,d.get("result_id")] for a,b,d,_ in chunks])


def analyze(scope, receipts, reserves_only=False):
    s = normalize(scope)
    plan = prepare(s, reserves_only=reserves_only)
    docs, chunks = match(s, plan, receipts)
    evidence = {k:d.get("result_id") for k,d in docs.items()}
    evidence["events"] = [[a,b,d.get("result_id")] for a,b,d,_ in chunks]
    out = dict(scope=s, identity_verified=identity(s, docs.get("identity"), plan["identity"]),
               evidence=evidence, reference=None, target=None, change=None, flows=None, missing_log_ranges=[], gaps=[])
    if not out["identity_verified"]:
        out["gaps"].append("Pool identity is unresolved at the reference block.")
        return out
    ref, end = (snapshot(s,k,docs) for k in ("reference","target"))
    out.update(reference=ref,target=end)
    if any(d0 != d1 for d0,d1 in zip(ref["decimals"],end["decimals"]) if None not in (d0,d1)):
        raise ValueError("Currency decimals changed between the two cutoffs.")
    delta_raw = [str(int(b)-int(a)) if None not in (a,b) else None for a,b in zip(ref["balances_raw"],end["balances_raw"])]
    change = dict(balances_raw=delta_raw, balances=[b-a if None not in (a,b) else None for a,b in zip(ref["balances"],end["balances"])],
                  value_usd=None, quantity_effect_usd=None, repricing_effect_usd=None, active_liquidity=None)
    out["change"] = change
    if ref["value_usd"] is not None and end["value_usd"] is not None:
        change.update(value_usd=end["value_usd"]-ref["value_usd"],
                      quantity_effect_usd=sum(n*p for n,p in zip(change["balances"],ref["usd_prices"])),
                      repricing_effect_usd=sum(n*(p-q) for n,p,q in zip(end["balances"],end["usd_prices"],ref["usd_prices"])))
    elif s["usd_feeds"] or not reserves_only:
        out["gaps"].append("USD attribution requires both quantities and fresh dated USD prices at both cutoffs.")
    if None in delta_raw:
        out["gaps"].append("The requested historical reserves were only partially available.")
    if reserves_only:
        out["mode"] = "reserves"
        return out
    events, missing = read_events(s, chunks, end["block_hash"])
    out["missing_log_ranges"] = missing
    if s["version"] != "v2":
        if ref["near_price"] and end["near_price"]:
            change["active_liquidity"] = str(int(end["near_price"]["active_liquidity"])-int(ref["near_price"]["active_liquidity"]))
        else:
            out["gaps"].append("Concentrated-liquidity state is incomplete.")
    if out["missing_log_ranges"]:
        out["observed_lp"] = observed_lp(s["version"], events) if chunks else None
        out["gaps"].append("LP events cover only the retrieved blocks. Full-window totals require the missing ranges.")
    else:
        result = flows(s["version"],events)
        out["flows"] = result
        if "accounted_change_raw" in result:
            result["unexplained_change_raw"] = [str(int(d)-int(m)) if d is not None else None
                                                for d,m in zip(delta_raw,result["accounted_change_raw"])]
            if any(n is not None and int(n) for n in result["unexplained_change_raw"]):
                out["gaps"].append("Observed events leave a balance residual. Keep it unattributed.")
        else:
            result["modeled_core_principal"] = v4_principal(events,ref["near_price"])
            out["gaps"].append("v4 modeled core principal excludes hook effects, fees and rounding. Cash attribution needs settlement evidence.")
    return out


def overview(report):
    flow = report["flows"]
    if report.get("observed_lp") is not None:
        report["observed_lp"].pop("position_events", None)
    if flow is not None:
        flow.pop("position_events",None)
    return report


def json_value(value):
    if isinstance(value,D):
        return format(value,"f")
    raise TypeError(type(value).__name__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope",required=True,type=json.loads)
    parser.add_argument("--prepare",choices=["identity","reference","target","events","all"])
    parser.add_argument("--blocks",type=int,nargs=2)
    parser.add_argument("primary",nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--lp-only", action="store_true")
    mode.add_argument("--reserves-only", action="store_true")
    parser.add_argument("--summary",action="store_true")
    parser.add_argument("--receipt-ids",type=json.loads,default=[])
    args = parser.parse_args()
    scope = normalize(args.scope, lp_only=args.lp_only)
    if args.lp_only and args.prepare:
        if args.prepare != "events" or args.primary:
            parser.error("--lp-only prepares only events")
        bounds = args.blocks or (scope["reference_block"]+1, scope["target_block"])
        output = log_request(scope, *bounds, lp_only=True)
    elif args.prepare and not args.primary:
        if args.reserves_only and args.prepare == "events":
            parser.error("--reserves-only does not request event logs")
        plan = prepare(scope, reserves_only=args.reserves_only)
        if args.prepare == "events" and args.blocks:
            output = log_request(scope,*args.blocks)
        elif args.blocks:
            parser.error("--blocks applies to an events request")
        elif args.prepare in ("identity","events"):
            output = plan[args.prepare]
        else:
            output = {k:v for k,v in plan.items() if args.prepare == "all" or k.startswith(args.prepare+".")}
    elif args.primary and not args.prepare and not args.blocks:
        directory = data_directory(args.primary)
        receipts = [read_input(args.primary), *(read_input(i,directory) for i in args.receipt_ids)]
        if args.lp_only:
            output = lp_analysis(scope, receipts)
            if args.summary and output["observed"] is not None:
                output["observed"].pop("position_events", None)
        else:
            output = analyze(scope, receipts, reserves_only=args.reserves_only)
            if args.summary:
                output = overview(output)
    else:
        parser.error("Prepare requests or supply the saved query receipts.")
    print(json.dumps(output,default=json_value,allow_nan=False))

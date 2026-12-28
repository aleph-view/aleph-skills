"""Compare supplied direct or multi-hop routes using exact, block-matched saved pool quotes."""
import argparse
from decimal import Decimal as D, getcontext
import json

from pool_requests import address, integer
from skill_inputs import data_directory, read_input

getcontext().prec = 180


def compare(paths, docs, tolerance_bps=None):
    if not paths or any(not p for p in paths):
        raise ValueError("Supply at least one nonempty candidate route.")
    if tolerance_bps is not None:
        integer(tolerance_bps, 0, 9999)
    common, routes = None, []
    for path in paths:
        pools, hops, token_path = [], [], []
        spot, retained = D(1), D(1)
        for j, step in enumerate(path):
            doc = docs[step["result_id"]]
            if doc.get("source") != "run_python" or doc["result"].get("exit_code") != 0:
                raise ValueError("Expected a saved successful execution-cost quote.")
            q = json.loads(doc["result"]["stdout"])
            if q["mode"] != "pinned_pool_quote" or not q.get("evidence") or not all(q["evidence"]):
                raise ValueError("Expected a block-pinned pool quote with source receipts.")
            identity = q["network"], q["block"], q["block_hash"]
            pool = address(step["pool"])
            row, = [r for r in q["routes"] if r["pool"] == pool and "amount_out_raw" in r]
            if j:
                if (identity != start[:3] or q["token_in"] != token_path[-1]
                        or q["amount_in_raw"] != last_out or q["decimals"][0] != last_scale):
                    raise ValueError("Adjacent hops must consume the exact preceding output at the same block.")
            else:
                start = (*identity, q["token_in"], q["amount_in_raw"], q["decimals"][0])
                token_path.append(q["token_in"])
            if pool in pools or q["token_out"] in token_path:
                raise ValueError("Repeated pools or currencies require stateful route simulation.")
            token_path.append(q["token_out"])
            last_out, last_scale = row["amount_out_raw"], q["decimals"][1]
            pools.append(pool)
            hops.append(dict(pool=pool, fee_bps=row["fee_bps"], amount_in_raw=q["amount_in_raw"],
                             amount_out_raw=last_out, result_id=step["result_id"]))
            spot *= D(row["mid_out_per_in"])
            retained *= 1-D(row["fee_bps"])/10000
        basis = (*start, token_path[-1], last_scale)
        if common is not None and basis != common:
            raise ValueError("Candidate routes must match chain, block hash, endpoint tokens, decimals and order size.")
        common = basis
        effective = (D(last_out)/D(start[4])).scaleb(start[5]-last_scale)
        row = dict(tokens=token_path, hops=hops, amount_out_raw=last_out, expected_out=D(last_out).scaleb(-last_scale),
                   effective_out_per_in=effective, mid_out_per_in=spot, fee_inclusive_shortfall_bps=(1-effective/spot)*10000,
                   size_impact_bps=(1-effective/(spot*retained))*10000)
        if tolerance_bps is not None:
            row["minimum_out_raw"] = str(int(last_out)*(10000-tolerance_bps)//10000)
        routes.append(row)
    routes.sort(key=lambda r: -int(r["amount_out_raw"]))
    return dict(network=common[0], block=common[1], block_hash=common[2], token_in=common[3],
                amount_in_raw=common[4], token_out=common[6], ranked_by_pool_output_before_gas=routes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary")
    parser.add_argument("--paths", type=json.loads, required=True)
    parser.add_argument("--tolerance-bps", type=int)
    args = parser.parse_args()
    doc = read_input(args.primary)
    docs = {doc["result_id"]:doc}
    for path in args.paths:
        for hop in path:
            rid = hop["result_id"]
            if rid not in docs:
                docs[rid] = read_input(rid, data_directory(args.primary))
    out = compare(args.paths, docs, args.tolerance_bps)
    print(json.dumps(out, default=lambda n: format(n, "f")))

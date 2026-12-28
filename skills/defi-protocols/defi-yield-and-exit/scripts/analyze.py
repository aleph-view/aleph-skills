"""Fee income needed at hypothetical hourly LP exits to match the initial basket."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re
import sys

from skill_inputs import data_directory, read_input


HOUR = 3600
DAY = 24 * HOUR


class EvidenceError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise EvidenceError(reason)


def address(value):
    require(re.fullmatch("0x[0-9a-fA-F]{40}", value), "Check Ethereum contract addresses")
    return value.lower()


def epoch(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(t.utcoffset() is not None, "Missing time zone")
    return t.timestamp()


def receipt(path, dataset):
    require(re.fullmatch("[a-f0-9]{32}", path.stem), "Use the original saved filename")
    if dataset == "onchain:pools:info":
        doc = read_input(str(path))
    else:
        # Preserve the precision of recorded price literals.
        doc = json.loads(path.read_bytes(), parse_float=Decimal)
    require(doc["result_id"] == path.stem and doc["dataset_id"].removeprefix("data:") == dataset,
            "Mismatched receipt")
    for obj in (doc, doc["result"], doc["result"].get("meta", {})):
        require(not any(obj.get(k) for k in ("partial", "error", "truncated", "has_more")),
                "Require a complete saved document")
    return doc, epoch(doc["saved_at"])


def market(info, chart, target, start):
    pool, = info["result"]["pools"]
    context, = chart["result"]["context"]
    params = info["params"]
    scope = chart["params"]
    require(params["network"] == scope["network"] == "eth" and pool["resource_type"] == "pool"
            and pool["resource_id"].lower() == "eth_" + target
            and address(params["address"]) == address(pool["address"]) == address(scope["pool_address"]) == target,
            "Pool or network mismatch")
    require(epoch(pool["pool_created_at"]) <= start, "Pool created after the first opening")
    relationships = pool["relationships"]
    dex = relationships["dex"]["data"]
    require(dex["id"] == "uniswap_v3" and dex["type"] == "dex", "Expected Uniswap V3")
    included = info["result"]["included"]
    tokens = {}
    for leg, symbol, asset_id, decimals in (("base", "WETH", "weth", 18), ("quote", "USDC", "usd-coin", 6)):
        token = context[leg]
        contract = address(token["address"])
        resource = "eth_" + contract
        rel = relationships[leg + "_token"]["data"]
        require(rel["type"] == "token" and rel["id"].lower() == resource, "Token relationship mismatch")
        matches = [r["attributes"] for r in included
                   if r["resource_type"] == "token" and r["resource_id"].lower() == resource]
        require(len(matches) == 1 and address(matches[0]["address"]) == contract
                and matches[0]["symbol"] == token["symbol"] == symbol
                and matches[0]["market_asset_id"] == token["market_asset_id"] == asset_id
                and matches[0]["decimals"] == decimals, "Check both token contracts and units")
        tokens[leg] = contract
    require(tokens["base"] != tokens["quote"] and address(scope["token"]) == tokens["base"],
            "Expected an explicit WETH base token")
    tier = pool["pool_fee_percentage"]
    require(isinstance(tier, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", tier)
            and 0 < Decimal(tier) < 100, "Missing or invalid pool fee percentage")
    label = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*%\s*$", pool.get("name") or "")
    require(not label or Decimal(label[1]) == Decimal(tier), "Conflicting tier labels")
    return dict(network="eth", dex=dex["id"], pool=target, **tokens, observed_fee_pct=tier)


def prices(chart, captured, start, end):
    scope = chart["params"]
    require(scope["timeframe"] == "hour" and scope["aggregate"] == "1" and scope["currency"] == "usd"
            and scope["include_empty_intervals"] is False, "Require unfilled one-hour USD candles")
    before = scope["before_timestamp"]
    rows = chart["result"]["candles"]
    require(type(before) is int and end - 1 <= before < captured and type(scope["limit"]) is int
            and isinstance(rows, list) and 0 < len(rows) <= scope["limit"] <= 1000, "Check chart cutoff and limit")
    selected = {}
    for index, row in enumerate(rows):
        t = row["timestamp"]
        require(type(t) is int and t > 0 and t % HOUR == 0 and t <= before, "Invalid hourly opening")
        if not start <= t < end:
            continue
        require(t not in selected, "Duplicate candle in the selected window")
        values = [row[k] for k in ("open", "high", "low", "close")]
        require(all(type(x) in (int, Decimal) and Decimal(x).is_finite() and x > 0
                    and len(Decimal(x).as_tuple().digits) <= 34 and abs(Decimal(x).adjusted()) <= 50 for x in values),
                "Invalid or missing hourly price")
        opening, high, low, close = map(Decimal, values)
        require(low <= opening <= high and low <= close <= high, "Prices outside the hourly range")
        selected[t] = (index, opening, close)
    require(sorted(selected) == list(range(start, end, HOUR)), "Need all 72 hourly openings")
    return selected


def text(x):
    with localcontext() as ctx:
        ctx.prec = 18
        return format(+x, "f")


def exit_values(t, entry, bar):
    index, _, closing = bar
    ratio = closing / entry
    hold = (1 + ratio) / 2
    lp = ratio.sqrt()
    # Algebraically hold minus LP. Squaring first preserves small positive differences.
    gap = (lp - 1) ** 2 / 2
    return gap, dict(opening_s=t, exit_s=t + HOUR, source_index=index, close_usd=str(closing),
                     hold_return_pct=text((hold - 1) * 100), lp_before_fees_return_pct=text((lp - 1) * 100),
                     fee_per_initial_usd=text(gap), fee_bp_initial=text(gap * 10000),
                     loss_bp_vs_hold=text(gap * 10000 / hold))


def run(args):
    require(re.fullmatch("[a-f0-9]{32}", args.candles), "Supply a saved candle result ID")
    info, info_at = receipt(Path(args.receipt), "onchain:pools:info")
    chart, chart_at = receipt(data_directory(args.receipt) / (args.candles + ".json"), "onchain:charts:pool_ohlcv")
    earlier = min(info_at, chart_at)
    end = int(earlier // DAY) * DAY if args.end is None else args.end
    start = end - 3 * DAY
    require(start > 0 and end % DAY == 0 and end <= earlier, "Use a closed UTC midnight in Unix seconds")
    identity = market(info, chart, address(args.pool), start)
    grid = prices(chart, chart_at, start, end)
    entry = grid[start][1]
    series = [exit_values(t, entry, grid[t]) for t in sorted(grid)]
    gaps, rows = zip(*series)
    high, low = max(gaps), min(gaps)

    def extreme(value):
        tied = [row for gap, row in series if gap == value]
        return dict(first=tied[0], tied_exits_s=[r["exit_s"] for r in tied])

    result = dict(status="hypothetical_exits", basis="full_range_equal_value_constant_product",
                  market=identity, initial_usd=1, assumed_usdc_usd=1, start_s=start, end_exclusive_s=end,
                  entry_usd=str(entry), entry_source_index=grid[start][0], observed_hours=len(rows),
                  excluded_hours=len(chart["result"]["candles"]) - len(rows),
                  adjacent_price_gaps=sum(grid[t][1] != grid[t - HOUR][2] for t in grid if t > start),
                  largest=extreme(high), smallest=extreme(low), final=rows[-1],
                  final_minus_largest_bp_initial=text((gaps[-1] - high) * 10000),
                  final_pct_of_largest=text(gaps[-1] * 100 / high) if high else None,
                  actual_fees=None, actual_return=None, exit_capacity=None,
                  evidence=[dict(dataset=x["dataset_id"], result_id=x["result_id"], saved_at=x["saved_at"])
                            for x in (info, chart)])
    if args.hourly:
        result["exits"] = rows
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("receipt")
    parser.add_argument("--candles", required=True)
    parser.add_argument("--pool", required=True)
    parser.add_argument("--end", type=int, help="Exclusive end at UTC midnight in Unix seconds")
    parser.add_argument("--hourly", action="store_true", help="Include all individual exit comparisons")
    try:
        with localcontext() as context:
            context.prec = 80
            print(json.dumps(run(parser.parse_args()), allow_nan=False))
    except (ValueError, TypeError, AttributeError, ArithmeticError, KeyError, OSError, IndexError) as exc:
        reason = str(exc) if type(exc) is EvidenceError else "Missing or invalid evidence"
        print(json.dumps(dict(status="insufficient_evidence", reason=reason)))
        sys.exit(2)

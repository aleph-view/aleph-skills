"""Prepare or interpret one pool-scoped Bitquery aggregate for a directional USD comparison."""
import argparse
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from skill_inputs import read_input

WINDOWS = ("reference", "target")
SIDES = ("buy", "sell")
NETWORKS = {"eth": "Ethereum", "ethereum": "Ethereum", "solana": "Solana", "base": "Base",
            "bsc": "Binance Smart Chain", "arbitrum": "Arbitrum", "polygon": "Matic", "polygon_pos": "Matic", "matic": "Matic"}
QUERY = """query PoolPressure($venue: Trading_Trade_Input_Pair_InputType!, $members: [Trading_Trade_FilterAny!]!,
                   $referenceStart: DateTime!, $referenceEnd: DateTime!, $targetStart: DateTime!, $targetEnd: DateTime!) {
  Trading {
    reference_control: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $referenceStart, before: $referenceEnd}}}) {
      Pair { Pool { Address Id } Token { Address } QuoteToken { Address } }
      Block { first: Time(minimum: Block_Time) last: Time(maximum: Block_Time) }
      observations: count
    }
    target_control: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $targetStart, before: $targetEnd}}}) {
      Pair { Pool { Address Id } Token { Address } QuoteToken { Address } }
      Block { first: Time(minimum: Block_Time) last: Time(maximum: Block_Time) }
      observations: count
    }
    reference: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $referenceStart, before: $referenceEnd}}}) {
      Side swaps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
      usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}})
    }
    target: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $targetStart, before: $targetEnd}}}) {
      Side swaps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
      usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}})
    }
  }
}"""


# Match archived receipts only. Never submit the legacy all-history statement.
ARCHIVED_QUERY = """query PoolPressure($venue: Trading_Trade_Input_Pair_InputType!, $members: [Trading_Trade_FilterAny!]!,
                   $referenceStart: DateTime!, $referenceEnd: DateTime!, $targetStart: DateTime!, $targetEnd: DateTime!) {
  Trading {
    bounds: Trades(where: {Pair: $venue, any: $members}) {
      Pair { Pool { Address Id } Token { Address } QuoteToken { Address } }
      Block { first: Time(minimum: Block_Time) last: Time(maximum: Block_Time) }
      observations: count
    }
    reference_control: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $referenceStart, before: $referenceEnd}}}) { observations: count }
    target_control: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $targetStart, before: $targetEnd}}}) { observations: count }
    reference: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $referenceStart, before: $referenceEnd}}}) {
      Side swaps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
      usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}})
    }
    target: Trades(where: {Pair: $venue, any: $members, Block: {Time: {since: $targetStart, before: $targetEnd}}}) {
      Side swaps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
      usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}})
    }
  }
}"""


def instant(value):
    if type(value) is int:
        return datetime.fromtimestamp(value, timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def address(value):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise ValueError("Supply verified network and pair identifiers.")
    return value.lower() if re.fullmatch(r"0x(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", value) else value


def prepare(scope):
    name = address(scope["network"])
    provider = NETWORKS.get(name.lower())
    explicit = scope.get("bitquery_network")
    if provider and explicit and provider != explicit:
        raise ValueError("The Bitquery network conflicts with the Research network.")
    network = provider or explicit
    if not isinstance(network, str) or not network.strip():
        raise ValueError("Supply the verified Bitquery network name.")
    pool, token, counter = (address(scope[k]) for k in ("pool", "token", "counter_token"))
    if token == counter or scope.get("side") not in ("base", "quote"):
        raise ValueError("Supply distinct pair contracts and the verified target side.")
    pool_filter = {"Id" if re.fullmatch(r"0x[0-9a-f]{64}", pool) else "Address": {"is": pool}}
    if scope.get("bitquery_pool_id"):
        pool_id = address(scope["bitquery_pool_id"])
        if "Id" in pool_filter and pool_id != pool:
            raise ValueError("Conflicting pool identifiers.")
        pool_filter["Id"] = {"is": pool_id}
    pair_filter = [{"Pair": {"Token": {"Address": {"is": base}}, "QuoteToken": {"Address": {"is": quote}}}}
                   for base, quote in ((token, counter), (counter, token))]
    variables = {"venue": {"Market": {"Network": {"is": network}}, "Pool": pool_filter}, "members": pair_filter}
    previous_end = None
    for window in WINDOWS:
        start, end = map(instant, scope[window])
        if start >= end or (previous_end is not None and start < previous_end):
            raise ValueError("Supply positive, ordered, disjoint UTC windows.")
        previous_end = end
        variables[window+"Start"] = start.isoformat().replace("+00:00", "Z")
        variables[window+"End"] = end.isoformat().replace("+00:00", "Z")
    return dict(method="graphql", query=QUERY, variables=variables, as_file=True)


def query_tokens(query):
    # The published statement uses GraphQL names, punctuation and integer constants.
    return re.findall(r"[_A-Za-z][_0-9A-Za-z]*|[0-9]+|[^\s,]", re.sub(r"#[^\r\n]*", "", query))


def count(row, key):
    n = row[key]
    if type(n) is int and n >= 0:
        return n
    if isinstance(n, str) and n.isascii() and n.isdecimal():
        return int(n)
    raise ValueError(f"Invalid aggregate count for {key}.")


def window_result(panel, window, bounds, target_is_quote, interval, verified_rows=False):
    rows, control = panel[window], panel[window+"_control"]
    if not isinstance(rows, list) or not isinstance(control, list) or len(control) > 1:
        raise ValueError("Expected grouped sides and one independent window count.")
    total = count(control[0], "observations") if control else 0
    start, end = map(instant, interval)
    bracketed = bool(bounds and bounds[0] <= start and end <= bounds[1])
    if total and (not bounds or end <= bounds[0] or start > bounds[1]):
        raise ValueError("Window counts conflict with the indexed pool bounds.")
    available = bracketed or total > 0
    summary = {s: dict(directional_swaps=0 if available else None, priced_swaps=0 if available else None,
                       usd=Decimal(0) if available else None, mean_usd=None) for s in SIDES}
    seen, grouped, unknown, unpriced = set(), 0, 0, 0
    priced_turnover = Decimal(0)
    unclassified_usd = Decimal(0)
    for row in rows:
        side = row["Side"]
        if side in seen:
            raise ValueError("Duplicate direction in the provider aggregation.")
        seen.add(side)
        swaps, priced = count(row,"swaps"), count(row,"priced")
        grouped += swaps
        try:
            amount = Decimal(0) if not priced and row["usd"] is None else Decimal(str(row["usd"]))
        except InvalidOperation as exc:
            raise ValueError("Invalid aggregated USD amount.") from exc
        if not amount.is_finite() or amount < 0 or priced > swaps or ((priced > 0) != (amount > 0)):
            raise ValueError("Counts and USD sum disagree.")
        priced_turnover += amount
        unpriced += swaps-priced
        if side not in ("Buy", "Sell"):
            unknown += swaps
            unclassified_usd += amount
            continue
        key = ("sell" if side == "Buy" else "buy") if target_is_quote else side.lower()
        summary[key] = dict(directional_swaps=swaps, priced_swaps=priced,
                            usd=amount if priced or not swaps else None,
                            mean_usd=amount/priced if priced else None)
    if grouped != total:
        raise ValueError("Directional group counts disagree with the independent window count.")
    buy, sell = (summary[s]["usd"] for s in SIDES)
    directional_turnover = buy + sell if buy is not None and sell is not None else None
    full = (bracketed or verified_rows) and not unknown and not unpriced
    summary.update(turnover_usd=priced_turnover if available and not unpriced else None,
                   observed_priced_turnover_usd=priced_turnover if available and (not total or total > unpriced) else None,
                   signed_traded_usd=buy-sell if directional_turnover is not None and not unknown and not unpriced else None,
                   buy_share_pct=100*buy/directional_turnover if directional_turnover else None,
                   basis="indexed_window_rows" if verified_rows and full else "complete_source_window" if full else "observed_priced_subset" if total else "unavailable")
    return summary, dict(index_brackets_window=bracketed, control_verified_rows=verified_rows, amount_population_complete=full, indexed_swaps=total if available else None,
                         unclassified_swaps=unknown if available else None,
                         unclassified_priced_usd=unclassified_usd if available else None, unpriced_swaps=unpriced if available else None,
                         duration_seconds=(end-start).total_seconds())


def compare(ref, target):
    r, t = ref["buy_share_pct"], target["buy_share_pct"]
    diff = t-r if r is not None and t is not None else None
    out = {"buy_share_change_pp": diff, "target_usd_leader": None if t is None else
           ("buy" if t > 50 else "sell" if t < 50 else "equal")}
    for side in SIDES:
        a, b = ref[side]["usd"], target[side]["usd"]
        out[side+"_usd_change"] = b-a if a is not None and b is not None else None
    out["count_effect_pp"] = out["mean_size_effect_pp"] = None
    if diff is None or any(m[s]["mean_usd"] is None for m in (ref,target) for s in SIDES):
        return out
    def mixed(counts, means):
        buy, sell = (counts[s]["priced_swaps"] * means[s]["mean_usd"] for s in SIDES)
        return 100*buy/(buy+sell) if buy+sell else None
    new_counts, new_means = mixed(target, ref), mixed(ref, target)
    if new_counts is not None and new_means is not None:
        effect = ((new_counts-r) + (t-new_means))/2
        out.update(count_effect_pp=effect, mean_size_effect_pp=diff-effect)
    return out


def analyze(scope, receipt=None, errors=()):
    req = prepare(scope)
    variables = req["variables"]
    evidence = dict(source="Bitquery Trading.Trades", variables=variables, notional_field="AmountsInUsd.Quote",
                    direction_basis="Indexed Side relative to Pair.Token, inverted for the held quote token.")
    panel = None
    bounds = None
    intervals = {}
    target_is_quote = False
    gap = None
    if receipt is None:
        if not errors:
            raise ValueError("Supply the saved aggregate receipt or the actual query error.")
        gap = "source_unavailable"
    else:
        statement = query_tokens(receipt.get("query") or "")
        archived = statement == query_tokens(ARCHIVED_QUERY)
        if (receipt.get("method") != "graphql" or receipt.get("variables") != variables
                or not (archived or statement == query_tokens(QUERY)) or receipt["result"].get("errors")
                or any(receipt.get(k) for k in ("error", "partial", "truncated", "has_more"))):
            raise ValueError("Expected the published Bitquery aggregate and matching pool, pair and window variables.")
        evidence.update(receipt=receipt.get("result_id"), captured_at=receipt.get("saved_at") or receipt.get("queried_at"))
        panel = receipt["result"]["data"]["Trading"]
        if archived:
            markets = [r for r in panel["bounds"] if count(r, "observations")]
        else:
            markets = []
            for window in WINDOWS:
                controls = panel[window+"_control"]
                if not isinstance(controls, list) or len(controls) > 1:
                    raise ValueError("Ambiguous independent pool or pair count.")
                if not controls or not count(controls[0], "observations"):
                    if panel[window]:
                        raise ValueError("Directional rows lack a positive independent control.")
                    continue
                row = controls[0]
                first, last = (instant(row["Block"][k]) for k in ("first", "last"))
                start, end = map(instant, scope[window])
                if not start <= first <= last < end:
                    raise ValueError("Control observation outside the selected time interval.")
                if markets and markets[0]["Pair"] != row["Pair"]:
                    raise ValueError("Inconsistent indexed pair or orientation across windows.")
                intervals[window] = (first, last)
                markets = [row]
            evidence["observed_trade_spans"] = {w: [t.isoformat() for t in pair] for w, pair in intervals.items()}
            evidence["population"] = "Returned indexed rows only. Index continuity is unverified."
        if len(markets) == 1:
            row = markets[0]
            pair = row["Pair"]
            base, quote = address(pair["Token"]["Address"]), address(pair["QuoteToken"]["Address"])
            if {base, quote} != {address(scope["token"]), address(scope["counter_token"])}:
                raise ValueError("The indexed pair differs from the Research selection.")
            for key, rule in variables["venue"]["Pool"].items():
                if address(pair["Pool"][key]) != rule["is"]:
                    raise ValueError("The indexed pool differs from the Research selection.")
            target_is_quote = quote == address(scope["token"])
            evidence.update(provider_base=base, provider_quote=quote, provider_pool=pair["Pool"])
            if archived:
                bounds = tuple(instant(row["Block"][k]) for k in ("first","last"))
                if bounds[0] > bounds[1]:
                    raise ValueError("Invalid pool index bounds.")
                evidence.update(first_indexed=bounds[0].isoformat(), last_indexed=bounds[1].isoformat())
        else:
            gap = "no_indexed_pool_pair" if not markets else "ambiguous_pool_or_orientation"

    measurements, coverage = {}, {}
    for w in WINDOWS:
        if gap:
            empty = {w: [], w+"_control": []}
            measurements[w], coverage[w] = window_result(empty, w, None, False, scope[w])
        else:
            measurements[w], coverage[w] = window_result(
                panel, w, intervals.get(w, bounds), target_is_quote, scope[w], verified_rows=w in intervals)
    full = all(coverage[w]["amount_population_complete"] for w in WINDOWS)
    observed = compare(measurements["reference"], measurements["target"])
    if full:
        comparison = observed
    else:
        measurements["observed_priced_subset_comparison"] = observed
        comparison = dict.fromkeys(observed)
        if coverage["target"]["amount_population_complete"]:
            comparison["target_usd_leader"] = observed["target_usd_leader"]
    measurements["comparison"] = comparison
    measurements["excluding_flagged"] = dict(status="unavailable", reason="The Bitquery aggregate has no anomaly-flag split.")
    delta = comparison["buy_share_change_pp"]
    status = "measured" if delta is not None else "unresolved"
    coverage.update(comparison_status=status, source_gap=gap, errors=list(errors),
                    source_population="Bitquery-indexed pool activity. Priced counts require positive quote-leg USD.")
    findings = []
    def finding(statement, path="/measurements/comparison"):
        findings.append(dict(statement=statement, measurement_ref=path))
    if delta is None:
        finding("The available aggregates do not establish a two-window buy-share change.")
    else:
        leader = comparison["target_usd_leader"]
        balance = "The sides were equal." if leader == "equal" else f"{leader.capitalize()} USD led in the target window."
        finding(f"Buy share moved from {measurements['reference']['buy_share_pct']:.2f}% to "
                f"{measurements['target']['buy_share_pct']:.2f}% ({delta:+.2f} percentage points). {balance}")
        finding(f"Buy USD changed by {comparison['buy_usd_change']:+,.2f} and sell USD by {comparison['sell_usd_change']:+,.2f}.")
        if comparison["count_effect_pp"] is not None:
            finding(f"Relative swap counts contributed {comparison['count_effect_pp']:+.2f} pp and mean priced swap sizes "
                    f"contributed {comparison['mean_size_effect_pp']:+.2f} pp.")
    if coverage["reference"]["duration_seconds"] != coverage["target"]["duration_seconds"]:
        finding("The two periods differ in duration. Raw count and USD changes compare totals over unequal spans.",
                "/coverage_and_limitations")
    return dict(analysis_scope=scope, measurements=measurements, findings=findings, evidence=evidence,
                coverage_and_limitations=coverage, investigation_leads=[])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", nargs="?")
    p.add_argument("--scope", type=json.loads, required=True)
    p.add_argument("--prepare", action="store_true", help="Return the executable Bitquery aggregate request.")
    p.add_argument("--error", action="append", default=[], help="Actual source error or reference.")
    args = p.parse_args()
    if sum((args.prepare, bool(args.receipt), bool(args.error))) != 1:
        p.error("Select --prepare, a saved aggregate receipt, or --error.")
    result = prepare(args.scope) if args.prepare else analyze(args.scope, read_input(args.receipt) if args.receipt else None, args.error)
    print(json.dumps(result, default=float, allow_nan=False))

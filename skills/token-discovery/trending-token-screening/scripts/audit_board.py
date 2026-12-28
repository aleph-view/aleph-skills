#!/usr/bin/env python3
"""Compute metrics for global or network pool rankings and audit older token snapshots."""

import json
import math
import re
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from statistics import quantiles

from anomaly_rules import ENCLOSING_WINDOW, scale_ranks

DATASET_ID = "data:onchain:new_trending_pools:trending"
SOURCE_DATASET_ID = "onchain:new_trending_pools:trending"
POOL_LIST_ID = "onchain:new_trending_pools:trending_pools_all"
NETWORK_POOLS_ID = "onchain:new_trending_pools:trending_pools"
POOL_WINDOWS = {"5m": "m5", "1h": "h1", "6h": "h6", "24h": "h24"}
WINDOW_HOURS = {"m5": 5 / 60, "h1": 1, "h6": 6, "h24": 24}
COMPARISON_HOURS = {**WINDOW_HOURS, "m15": 0.25, "m30": 0.5, "h48": 48}
SMALL_AVERAGE_SWAP_USD = 10
VALID_INTERVALS = {"5m", "1h", "6h", "24h"}
VALID_MODES = {"live", "supplied_snapshot"}
VALID_ORDERINGS = {"default", "volume", "swaps", "liquidity", "marketcap"}
VALID_DIRECTIONS = {"desc", "asc"}
PARAM_DEFAULTS = {"chain": "all", "interval": "5m", "limit": 50, "order_by": "default", "direction": "desc"}
CHAIN_ALIASES = {"eth": "ethereum", "avax": "avalanche"}
CHAIN_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def error(code, message):
    return {"errors": [{"code": code, "message": message}], "ok": False}


def is_integer(value, minimum=None, maximum=None):
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    if minimum is not None and value < minimum:
        return False
    return maximum is None or value <= maximum


def is_number(value, minimum=None):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    if not math.isfinite(value):
        return False
    return minimum is None or value >= minimum


def normalize_timestamp(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def adapt_reader_input(payload):
    """Normalize documented reader output without accepting unrelated IDs."""
    if not isinstance(payload, dict):
        return payload

    adapted = dict(payload)
    raw_dataset_id = adapted.get("dataset_id")
    if raw_dataset_id == SOURCE_DATASET_ID:
        adapted["dataset_id"] = DATASET_ID
        adapted["_raw_dataset_id"] = raw_dataset_id
    elif raw_dataset_id == DATASET_ID:
        adapted["dataset_id"] = DATASET_ID

    if "tokens" not in adapted and isinstance(adapted.get("result"), dict):
        adapted["tokens"] = adapted["result"].get("tokens")
        adapted.setdefault("mode", "live")

    return adapted


def address_key(row, field):
    chain = row.get("chain")
    address = row.get(field)
    if not isinstance(chain, str) or not CHAIN_PATTERN.fullmatch(chain) or chain == "all":
        return None
    if not isinstance(address, str) or not address:
        return None
    if re.fullmatch(r"0[xX](?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", address):
        address = address.lower()
    return CHAIN_ALIASES.get(chain, chain), address


def duplicate_addresses(rows, field):
    counts = Counter(address_key(row, field) for row in rows)
    return {key for key, count in counts.items() if key is not None and count > 1}


def ratio(numerator, denominator, missing_reason, invalid_reason, zero_reason):
    if numerator is None or denominator is None:
        return {"reason": missing_reason, "value": None}
    if not is_number(numerator, 0) or not is_number(denominator, 0):
        return {"reason": invalid_reason, "value": None}
    if denominator == 0:
        return {"reason": zero_reason, "value": None}
    return {"reason": None, "value": numerator / denominator}


def validate(payload):
    if not isinstance(payload, dict):
        return error("invalid_root", "Input must be a JSON object.")
    if payload.get("dataset_id") != DATASET_ID:
        return error(
            "invalid_dataset",
            "dataset_id must be data:onchain:new_trending_pools:trending or its documented source form.",
        )
    if payload.get("mode") not in VALID_MODES:
        return error("invalid_mode", "mode must be live or supplied_snapshot.")

    params = payload.get("params")
    if not isinstance(params, dict):
        return error("invalid_params", "params must be a JSON object.")
    params = PARAM_DEFAULTS | params
    chain = params["chain"]
    if not isinstance(chain, str) or not CHAIN_PATTERN.fullmatch(chain):
        return error("invalid_chain", "params.chain must be a valid Aleph chain name or provider network ID.")
    if params.get("interval") not in VALID_INTERVALS:
        return error("invalid_interval", "params.interval must be 5m, 1h, 6h, or 24h.")
    limit = params.get("limit")
    if not is_integer(limit, 1, 100):
        return error("invalid_limit", "params.limit must be an integer from 1 through 100.")
    if params.get("order_by") not in VALID_ORDERINGS:
        return error("invalid_order_by", "params.order_by must be default, volume, swaps, liquidity, or marketcap.")
    if params.get("direction") not in VALID_DIRECTIONS:
        return error("invalid_direction", "params.direction must be desc or asc.")

    request_id = payload.get("request_id")
    if request_id is not None:
        try:
            uuid.UUID(request_id)
        except (ValueError, TypeError, AttributeError):
            return error("invalid_request_id", "request_id must be null or a UUID string.")
    queried_at = payload.get("queried_at")
    if queried_at is not None and normalize_timestamp(queried_at) is None:
        return error("invalid_queried_at", "queried_at must be null or a timezone-aware ISO 8601 timestamp.")

    tokens = payload.get("tokens")
    if not isinstance(tokens, list):
        return error("invalid_tokens", "tokens must be a JSON array.")
    if any(not isinstance(row, dict) for row in tokens):
        return error("invalid_row", "Every tokens entry must be a JSON object.")
    return None


def metric_issues(row, selected_interval):
    issues = []
    checks = (
        ("price_change_pct", -100, False),
        ("volume_usd", 0, False),
        ("reserve_usd", 0, False),
        ("trade_count", 0, True),
        ("unique_traders", 0, True),
    )
    for field, minimum, integer in checks:
        value = row.get(field)
        if value is not None and not (is_integer(value, minimum) if integer else is_number(value, minimum)):
            issues.append("invalid_" + field)

    windows = row.get("activity_windows")
    if windows is not None and not isinstance(windows, dict):
        issues.append("invalid_activity_windows")
        return issues
    if not isinstance(windows, dict):
        return issues

    for window_name in {"5m", "1h", selected_interval}:
        window = windows.get(window_name)
        if window is None:
            continue
        if not isinstance(window, dict):
            issues.append("invalid_activity_windows." + window_name)
            continue
        for field in ("volume_usd", "buys", "sells"):
            value = window.get(field)
            if value is None:
                continue
            valid = is_number(value, 0) if field == "volume_usd" else is_integer(value, 0)
            if not valid:
                issues.append("invalid_activity_windows." + window_name + "." + field)
    return sorted(set(issues))


def valid_number_or_none(value, minimum=0):
    return value if is_number(value, minimum) else None


def valid_integer_or_none(value, minimum=0):
    return value if is_integer(value, minimum) else None


def pool_number(value, minimum=0):
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return None
    return valid_number_or_none(value, minimum)


def mapping(value):
    return value if isinstance(value, dict) else {}


def relation_id(pool, name):
    relation = mapping(mapping(pool.get("relationships")).get(name))
    value = mapping(relation.get("data")).get("id")
    return value if isinstance(value, str) and value else None


def pool_network(pool, params):
    network = relation_id(pool, "network")
    address, resource = pool.get("address"), pool.get("resource_id")
    if not network and isinstance(address, str) and address and isinstance(resource, str):
        suffix = "_" + address
        if resource.endswith(suffix) or (address.lower().startswith("0x") and resource.lower().endswith(suffix.lower())):
            network = resource[:-len(suffix)]
    return network or params.get("network")


def quotient(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def pool_age_hours(pool, as_of):
    created = normalize_timestamp(pool.get("pool_created_at"))
    if not as_of or not created:
        return None
    cutoff = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    start = datetime.fromisoformat(created.replace("Z", "+00:00"))
    return valid_number_or_none((cutoff - start).total_seconds() / 3600)


def pool_integer(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,30}", value):
        return int(value)
    return valid_integer_or_none(value)


def swap_count(trades):
    buys = pool_integer(trades.get("buys"))
    sells = pool_integer(trades.get("sells"))
    return buys + sells if buys is not None and sells is not None else None


def address_count(trades, swaps):
    addresses = pool_integer(trades.get("unique_traders"))
    if addresses is not None and swaps is not None and addresses > swaps:
        return None
    return addresses


def five_minute_pace(pool, age):
    volumes = mapping(pool.get("volume_usd"))
    trades = mapping(pool.get("transactions"))
    results = {}
    for metric, values in (
        ("volume_usd", [pool_number(volumes.get(w)) for w in ("m5", "m15", "m30")]),
        ("swaps", [swap_count(mapping(trades.get(w))) for w in ("m5", "m15", "m30")]),
    ):
        now, middle, long = values
        baseline = {}
        for label, recent, total, minutes, units in (
            ("previous_10m", now, middle, 15, 2), ("earlier_15m", middle, long, 30, 3)
        ):
            prior = None
            if age is not None and age >= minutes / 60 and recent is not None and total is not None and total >= recent:
                prior = (total - recent) / units
            baseline[label] = {"per_5m": prior, "multiple": quotient(now, prior),
                               "delta_per_5m": now - prior if now is not None and prior is not None else None}
        results[metric] = {"latest_5m": now, **baseline}
    return results


def compare_windows(pool, age, enclosing, recent, *, allow_partial=False):
    """Compare a rolling window to the disjoint part preceding it in the enclosing observation."""
    volumes = mapping(pool.get("volume_usd"))
    transactions = mapping(pool.get("transactions"))
    returns = mapping(pool.get("price_change_percentage"))
    enclosing_hours, recent_hours = COMPARISON_HOURS[enclosing], COMPARISON_HOURS[recent]
    full = None if age is None else age >= enclosing_hours
    prior_hours = None
    has_enclosing = any(source.get(enclosing) is not None for source in (volumes, transactions, returns))
    if has_enclosing and age is not None and (full or allow_partial):
        prior_hours = max(0, min(age, enclosing_hours) - recent_hours)
    usable_recent = age is not None and age >= recent_hours
    full_return = pool_number(returns.get(enclosing), -100)
    recent_return = pool_number(returns.get(recent), -100) if usable_recent else None
    prior_return = None
    if full and full_return is not None and recent_return is not None and recent_return > -100:
        prior_return = 100 * ((100 + full_return) / (100 + recent_return) - 1)

    result = {"age_hours": age, "enclosing_window": enclosing, "recent_window": recent,
              "history_covers_window": full, "has_enclosing_reading": has_enclosing,
              "recent_hours": recent_hours, "prior_hours": prior_hours,
              "prior_return_pct": prior_return, "recent_return_pct": recent_return}
    for name, multiple, total, last in (
        ("volume_usd", "volume_multiple", pool_number(volumes.get(enclosing)), pool_number(volumes.get(recent))),
        ("swaps", "swap_count_multiple", swap_count(mapping(transactions.get(enclosing))),
         swap_count(mapping(transactions.get(recent)))),
    ):
        recent_rate = quotient(last, recent_hours) if usable_recent else None
        prior_rate = None
        if total is not None and last is not None and total >= last:
            prior_rate = quotient(total - last, prior_hours)
        result["recent_" + name + "_per_hour"] = recent_rate
        result["prior_" + name + "_per_hour"] = prior_rate
        result[name + "_delta_at_recent_duration"] = (
            (recent_rate - prior_rate) * recent_hours if recent_rate is not None and prior_rate is not None else None)
        result[multiple] = quotient(recent_rate, prior_rate)
    for segment in ("recent", "prior"):
        result[segment + "_average_swap_usd"] = quotient(
            result[segment + "_volume_usd_per_hour"], result[segment + "_swaps_per_hour"])
    return result


def cap_move_threshold(cap):
    if cap is not None and cap >= 100_000_000:
        return 10
    if cap is not None and cap >= 10_000_000:
        return 20
    return None


def participation_by_pool(identities, counts, addresses):
    observations = {}
    for key, swaps, traders in zip(identities, counts, addresses):
        if key is None:
            continue
        observation = (swaps, traders) if swaps and traders else None
        if key in observations and observations[key] != observation:
            observation = None
        observations[key] = observation

    for key in identities:
        observation = observations.get(key)
        result = {"status": "unavailable", "addresses_per_100_swaps": None, "peer_count": 0,
                  "q1": None, "median": None, "q3": None}
        if observation:
            swaps, traders = observation
            density = 100 * traders / swaps
            peers = [100 * other[1] / other[0] for peer, other in observations.items()
                     if peer != key and other and swaps <= 2 * other[0] and other[0] <= 2 * swaps]
            result.update(addresses_per_100_swaps=density, peer_count=len(peers))
            if len(peers) >= 4:
                q1, median, q3 = quantiles(peers, n=4, method="inclusive")
                result.update(q1=q1, median=median, q3=q3)
                if q1 < q3:
                    result["status"] = "broad" if density >= q3 else "narrow" if density < q1 else "typical"
        yield result


def pool_page_error(payload, dataset):
    params = payload.get("params")
    if not isinstance(params, dict):
        return error("invalid_params", "Provide valid parameters for the selected pool dataset.")
    supported = {"duration", "page", "include", "include_community_data", "limit"}
    if dataset == NETWORK_POOLS_ID:
        supported.add("network")
        if not isinstance(params.get("network"), str) or not params["network"].strip():
            return error("missing_network", "The network pool board requires a network parameter.")
    duration = params.get("duration", "24h")
    page = params.get("page", 1)
    if (params.keys() - supported or not isinstance(duration, str) or duration not in POOL_WINDOWS
            or not is_integer(page, 1) or ("limit" in params and not is_integer(params["limit"], 1, 100))):
        return error("invalid_params", "Provide valid parameters for the selected pool dataset.")
    pools = mapping(payload.get("result")).get("pools")
    if not isinstance(pools, list) or any(not isinstance(pool, dict) for pool in pools):
        return error("invalid_pools", "result.pools must be a list of pool objects.")
    return None


def audit_pool_page(payload, dataset, measurement=None):
    invalid = pool_page_error(payload, dataset)
    if invalid:
        return invalid
    params = payload["params"]
    pools = payload["result"]["pools"]
    duration, page = params.get("duration", "24h"), params.get("page", 1)
    rows = []
    measurement = measurement or duration
    window = POOL_WINDOWS[measurement]
    as_of = (normalize_timestamp(payload.get("observed_at")) or normalize_timestamp(payload.get("queried_at"))
             or normalize_timestamp(payload.get("saved_at")))
    for position, pool in enumerate(pools, 1):
        trades = mapping(mapping(pool.get("transactions")).get(window))
        buys = pool_integer(trades.get("buys"))
        swaps = swap_count(trades)
        traders = address_count(trades, swaps)
        volumes = mapping(pool.get("volume_usd"))
        volume = pool_number(volumes.get(window))
        reserve = pool_number(pool.get("reserve_in_usd"))
        cap = pool_number(pool.get("market_cap_usd"))
        age = pool_age_hours(pool, as_of)
        price_change = pool_number(mapping(pool.get("price_change_percentage")).get(window), -100)
        threshold = cap_move_threshold(cap)
        cap_move = None
        if threshold is not None and price_change is not None and age is not None and age >= WINDOW_HOURS[window]:
            cap_move = abs(price_change) > threshold

        address = pool.get("address")
        network = pool_network(pool, params)
        base_token = relation_id(pool, "base_token")
        token_address = None
        if network and base_token and base_token.startswith(network + "_"):
            token_address = base_token[len(network) + 1:] or None
        rows.append({
            "page_position": position, "network": network, "pool_address": address,
            "token_address": token_address, "name": pool.get("name"),
            "trade_count": swaps, "unique_traders": traders, "volume_usd": volume,
            "price_change_pct": price_change, "age_hours": age, "market_cap_usd": cap,
            "average_swap_usd": quotient(volume, swaps), "pool_volume_to_market_cap": quotient(volume, cap),
            "cap_move_threshold_pct": threshold, "cap_move": cap_move,
            "reserve_usd": reserve, "swaps_per_address": quotient(swaps, traders),
            "buy_count_share": quotient(buys, swaps), "volume_to_reserve": quotient(volume, reserve),
            "nested_5m_to_1h_volume_share": quotient(pool_number(volumes.get("m5")), pool_number(volumes.get("h1"))),
        })
        enclosing = ENCLOSING_WINDOW[window]
        if window == "m5":
            prices = mapping(pool.get("price_change_percentage"))
            has_15m_price_only = pool_number(prices.get("m30"), -100) is None and pool_number(prices.get("m15"), -100) is not None
            sources = (volumes, mapping(pool.get("transactions")), prices)
            if (age is not None and age < 0.5) or has_15m_price_only or all(source.get("m30") is None for source in sources):
                enclosing = "m15"
        comparison = compare_windows(pool, age, enclosing, window, allow_partial=window in ("h1", "h6"))
        rows[-1]["window_comparison"] = comparison
        if measurement == "5m":
            rows[-1]["five_minute_pace"] = five_minute_pace(pool, age)
        elif measurement == "1h":
            # Preserve the hourly pace fields consumed by older board reports.
            rows[-1]["hourly_pace"] = {key: comparison[key] for key in
                                      ("prior_hours", "prior_volume_usd_per_hour", "prior_swaps_per_hour",
                                       "volume_multiple", "swap_count_multiple")}
        if measurement in ("6h", "24h"):
            inner = "h1" if window == "h6" else "h6"
            rows[-1]["phase_comparison"] = compare_windows(pool, age, window, inner)
    identities = [address_key({"chain": row["network"], "pool_address": row["pool_address"]}, "pool_address")
                  for row in rows]
    for measured, hours in WINDOW_HOURS.items():
        volumes = []
        addresses = []
        counts = []
        turnovers = []
        for pool, row in zip(pools, rows):
            age = row["age_hours"]
            full = age is not None and age >= hours
            trades = mapping(mapping(pool.get("transactions")).get(measured))
            volume = pool_number(mapping(pool.get("volume_usd")).get(measured)) if full else None
            volumes.append(volume)
            swaps = swap_count(trades) if full else None
            counts.append(swaps)
            addresses.append(address_count(trades, swaps) if full else None)
            turnovers.append(quotient(volume, row["market_cap_usd"]))
        ranked_volumes = scale_ranks(identities, volumes)
        ranked_addresses = scale_ranks(identities, addresses)
        ranked_counts = scale_ranks(identities, counts)
        ranked_turnovers = scale_ranks(identities, turnovers)
        breadth = participation_by_pool(identities, counts, addresses)
        for i, (row, participation) in enumerate(zip(rows, breadth)):
            row.setdefault("scale_ranks", {})[measured] = {
                "volume_usd": ranked_volumes[i], "unique_traders": ranked_addresses[i],
                "swaps": ranked_counts[i], "pool_volume_to_market_cap": ranked_turnovers[i]}
            mean_size = quotient(volumes[i], counts[i])
            participation["average_swap_usd"] = mean_size
            participation["small_repeat_activity"] = (
                None if mean_size is None or mean_size <= 0 or participation["status"] == "unavailable"
                else ranked_counts[i]["band"] == "top30" and participation["status"] == "narrow"
                and mean_size < SMALL_AVERAGE_SWAP_USD
            )
            row.setdefault("participation", {})[measured] = participation
        if measured == window:
            break
    return {
        "ok": True, "dataset_id": payload["dataset_id"], "params": params,
        "queried_at": payload.get("queried_at"), "saved_at": payload.get("saved_at"),
        "duration": duration, "page": page, "returned_count": len(rows), "rows": rows,
    }


def audit(input_payload):
    dataset_id = mapping(input_payload).get("dataset_id")
    if isinstance(dataset_id, str):
        dataset = dataset_id.removeprefix("data:")
        if dataset in (POOL_LIST_ID, NETWORK_POOLS_ID):
            return audit_pool_page(input_payload, dataset)

    payload = adapt_reader_input(input_payload)
    invalid = validate(payload)
    if invalid is not None:
        return invalid

    params = PARAM_DEFAULTS | payload["params"]
    chain_scope = CHAIN_ALIASES.get(params["chain"], params["chain"])
    selected_interval = params["interval"]
    tokens = payload["tokens"]
    duplicate_tokens = duplicate_addresses(tokens, "token_address")
    duplicate_pools = duplicate_addresses(tokens, "pool_address")

    valid_rank_values = [row.get("rank") for row in tokens if is_integer(row.get("rank"), 1, 100)]
    rank_counts = Counter(valid_rank_values)
    duplicate_ranks = sorted(rank for rank, count in rank_counts.items() if count > 1)

    normalized_times = [normalize_timestamp(row.get("observed_at")) for row in tokens]
    time_counts = Counter(value for value in normalized_times if value is not None)
    canonical_time = None
    if time_counts:
        canonical_time = sorted(time_counts, key=lambda value: (-time_counts[value], value))[0]

    normalized_rows = []
    missing_token = []
    missing_pool = []
    checked = 0
    mismatch_ranks = []
    unavailable_ranks = []
    schema_issues = []

    for index, row in enumerate(tokens):
        rank = row.get("rank")
        rank_valid = is_integer(rank, 1, 100)
        token_address = row.get("token_address")
        pool_address = row.get("pool_address")
        observed_at = normalized_times[index]
        exclusions = []

        if not rank_valid:
            exclusions.append("invalid_rank")
        elif rank in duplicate_ranks:
            exclusions.append("duplicate_rank")
        if not isinstance(token_address, str) or not token_address:
            exclusions.append("missing_token_address")
            missing_token.append(rank)
        elif address_key(row, "token_address") in duplicate_tokens:
            exclusions.append("duplicate_token_address")
        if not isinstance(pool_address, str) or not pool_address:
            exclusions.append("missing_pool_address")
            missing_pool.append(rank)
        elif address_key(row, "pool_address") in duplicate_pools:
            exclusions.append("duplicate_pool_address")
        row_chain = row.get("chain")
        if not isinstance(row_chain, str) or not CHAIN_PATTERN.fullmatch(row_chain) or row_chain == "all":
            exclusions.append("invalid_chain")
        elif chain_scope != "all" and CHAIN_ALIASES.get(row_chain, row_chain) != chain_scope:
            exclusions.append("chain_mismatch")
        if row.get("interval") != selected_interval:
            exclusions.append("interval_mismatch")
        if observed_at is None:
            exclusions.append("invalid_observed_at")
        elif canonical_time is not None and observed_at != canonical_time:
            exclusions.append("observation_time_mismatch")

        issues = metric_issues(row, selected_interval)
        if issues:
            schema_issues.append({"index": index, "issues": issues, "rank": rank})

        windows = row.get("activity_windows")
        windows = windows if isinstance(windows, dict) else {}
        matching = windows.get(selected_interval)
        matching = matching if isinstance(matching, dict) else {}
        five_minute = windows.get("5m")
        five_minute = five_minute if isinstance(five_minute, dict) else {}
        one_hour = windows.get("1h")
        one_hour = one_hour if isinstance(one_hour, dict) else {}

        buys_raw = matching.get("buys")
        sells_raw = matching.get("sells")
        trade_raw = row.get("trade_count")
        buys = valid_integer_or_none(buys_raw)
        sells = valid_integer_or_none(sells_raw)
        trade_count = valid_integer_or_none(trade_raw)

        if buys is None or sells is None or trade_count is None:
            reconciled = None
            reconciliation_reason = "incomplete_or_invalid_window_fields"
            unavailable_ranks.append(rank)
        else:
            checked += 1
            reconciled = trade_count == buys + sells
            reconciliation_reason = None
            if not reconciled:
                mismatch_ranks.append(rank)

        if buys_raw is None or sells_raw is None:
            buy_share = {"reason": "missing_buy_or_sell_count", "value": None}
        elif buys is None or sells is None:
            buy_share = {"reason": "invalid_buy_or_sell_count", "value": None}
        else:
            buy_share = ratio(
                buys,
                buys + sells,
                "missing_buy_or_sell_count",
                "invalid_buy_or_sell_count",
                "zero_trade_total",
            )

        volume_to_reserve = ratio(
            row.get("volume_usd"),
            row.get("reserve_usd"),
            "missing_volume_or_reserve",
            "invalid_volume_or_reserve",
            "zero_reserve",
        )
        nested_share = ratio(
            five_minute.get("volume_usd"),
            one_hour.get("volume_usd"),
            "missing_5m_or_1h_volume",
            "invalid_5m_or_1h_volume",
            "zero_1h_volume",
        )

        normalized_rows.append({
            "buy_count_share": buy_share,
            "chain": row.get("chain"),
            "eligibility": {
                "identity_time_eligible": not exclusions,
                "reasons": sorted(set(exclusions)),
            },
            "interval": row.get("interval"),
            "metric_issues": issues,
            "nested_5m_to_1h_volume_share": nested_share,
            "observed_at": observed_at,
            "pool_address": pool_address,
            "price_change_pct": valid_number_or_none(row.get("price_change_pct"), -100),
            "rank": rank,
            "reserve_usd": valid_number_or_none(row.get("reserve_usd")),
            "symbol": row.get("symbol"),
            "token_address": token_address,
            "trade_count": trade_count,
            "transaction_reconciled": reconciled,
            "transaction_reconciliation_reason": reconciliation_reason,
            "unique_traders": valid_integer_or_none(row.get("unique_traders")),
            "volume_to_reserve": volume_to_reserve,
            "volume_usd": valid_number_or_none(row.get("volume_usd")),
        })

    contractual_ranks = sorted(set(valid_rank_values))
    rank_gaps = [] if not contractual_ranks else [
        value for value in range(1, max(contractual_ranks) + 1) if value not in contractual_ranks
    ]
    eligible_count = sum(row["eligibility"]["identity_time_eligible"] for row in normalized_rows)

    provenance = {
        "dataset_id": payload.get("dataset_id"),
        "mode": payload.get("mode"),
        "params": payload["params"],
        "queried_at": normalize_timestamp(payload.get("queried_at")) if payload.get("queried_at") else None,
        "request_id": payload.get("request_id"),
    }
    if params != payload["params"]:
        provenance["effective_params"] = params
    if payload.get("_raw_dataset_id") is not None:
        provenance["raw_dataset_id"] = payload["_raw_dataset_id"]

    return {
        "diagnostics": {
            "canonical_observed_at": canonical_time,
            "duplicate_pool_addresses": sorted({address for _, address in duplicate_pools}),
            "duplicate_ranks": duplicate_ranks,
            "duplicate_token_addresses": sorted({address for _, address in duplicate_tokens}),
            "missing_pool_address_ranks": missing_pool,
            "missing_token_address_ranks": missing_token,
            "observation_time_groups": [
                {"count": time_counts[value], "observed_at": value} for value in sorted(time_counts)
            ],
            "rank_gaps": rank_gaps,
            "schema_issues": schema_issues,
            "timestamp_consistent": len(time_counts) <= 1 and all(value is not None for value in normalized_times),
            "transaction_reconciliation": {
                "checked": checked,
                "mismatch_ranks": mismatch_ranks,
                "unavailable_ranks": unavailable_ranks,
            },
        },
        "ok": True,
        "provenance": provenance,
        "rows": normalized_rows,
        "summary": {
            "comparable_count": eligible_count,
            "eligible_identity_time_count": eligible_count,
            "requested_count": params["limit"],
            "returned_count": len(tokens),
        },
    }


def main():
    if len(sys.argv) != 2:
        result = error("usage", "Usage: audit_board.py INPUT_JSON")
    else:
        try:
            argument = sys.argv[1]
            if argument.lstrip().startswith("{"):
                payload = json.loads(argument)
            else:
                with open(argument, "r", encoding="utf-8") as handle:
                    payload = json.load(handle)
            result = audit(payload)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            result = error("input_read_error", str(exc))
        except Exception as exc:
            result = error("unexpected_error", exc.__class__.__name__ + ": " + str(exc))
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":"), sort_keys=True))


if __name__ == "__main__":
    main()

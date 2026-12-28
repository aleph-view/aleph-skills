"""Run method-specific calculations on a single frozen pool population."""
import argparse
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from collections import Counter
from decimal import Decimal

from anomaly_rules import MINUTES, number, rank_cohort
from audit_board import (NETWORK_POOLS_ID, POOL_LIST_ID, POOL_WINDOWS, address_key, error,
                         mapping, normalize_timestamp, pool_network, pool_page_error, relation_id)

def screening_valuation(pool):
    for field in ("market_cap_usd", "fdv_usd"):
        value = number(pool.get(field))
        if value is not None and value > 0:
            return field, value
    return None, None


def age_minutes(pool, timestamp):
    created = normalize_timestamp(pool.get("pool_created_at"))
    if not created or not timestamp:
        return None
    delta = datetime.fromisoformat(timestamp) - datetime.fromisoformat(created)
    return Decimal(delta // timedelta(microseconds=1)) / 60_000_000


def read_board(arg):
    return json.loads(arg) if arg.lstrip().startswith("{") else json.loads(Path(arg).read_text(encoding="utf-8"))


def observation_time(doc):
    for key in ("observed_at", "queried_at", "saved_at"):
        timestamp = normalize_timestamp(doc.get(key))
        if timestamp:
            return timestamp, key
    return None, None


def distinct_pools(doc, limit=None):
    """Keep one copy of identical observations and exclude conflicting identities from all cohorts."""
    params = doc["params"]
    unique, conflicts, omitted = {}, set(), []
    for position, pool in enumerate(doc["result"]["pools"][:limit], 1):
        network = pool_network(pool, params)
        key = address_key({"chain": network, "pool_address": pool.get("address")}, "pool_address")
        if key is None or (params.get("network") and network != params["network"]):
            omitted.append({"position": position, "reason": "invalid_identity_or_network"})
        elif key in unique:
            first = unique[key][1]
            ignored = {"address", "resource_id"}
            if any(pool.get(k) != first.get(k) for k in (pool.keys() | first.keys()) - ignored):
                conflicts.add(key)
            omitted.append({"position": position, "first_position": unique[key][0], "reason": "duplicate"})
        else:
            unique[key] = (position, pool)
    for key in conflicts:
        position, _ = unique.pop(key)
        omitted.append({"position": position, "reason": "conflicting_duplicate"})
    return unique, sorted(omitted, key=lambda item: item["position"])


def board_error(doc):
    dataset = mapping(doc).get("dataset_id")
    if not isinstance(dataset, str) or dataset.removeprefix("data:") not in (NETWORK_POOLS_ID, POOL_LIST_ID):
        return error("unsupported_board", "Supply a global or network trending pool receipt with result.pools.")
    return pool_page_error(doc, dataset.removeprefix("data:"))


def read_input(item, directory):
    if not isinstance(item, str):
        return item
    if item.lstrip().startswith("{"):
        return json.loads(item)
    path = Path(item)
    if re.fullmatch(r"[0-9a-f]{32}", path.name):
        path = path.with_suffix(".json")
    if path.parent == Path("."):
        path = directory / path
    return read_board(str(path))


def input_label(item, index):
    if isinstance(item, str) and not item.lstrip().startswith("{"):
        return Path(item).name
    return f"input {index}"


def daily_volumes(prior, current, current_rows, directory, current_label):
    """Use the caller's ordered observations; a missing slot breaks both adjacent comparisons."""
    days, observations = [], []
    items = list(prior) if isinstance(prior, (list, tuple)) else [prior]
    for index, item in enumerate([*items, current]):
        is_current = index == len(items)
        source = current_label if is_current else input_label(item, index + 1)
        day = {"source": source, "at": None}
        rows = {}
        try:
            doc = read_input(item, directory)
            invalid = board_error(doc)
            if invalid:
                day["error"] = invalid["errors"][0]["code"]
            else:
                stamp, basis = observation_time(doc)
                day.update(source=doc.get("result_id") or source, at=stamp, time_basis=basis)
                rows = current_rows if is_current else distinct_pools(doc)[0]
        except (OSError, UnicodeError, ValueError):
            day["error"] = "unreadable_input"
        days.append(day)
        observations.append(rows)

    pairs = []
    for earlier, later in zip(days, days[1:]):
        if not earlier["at"] or not later["at"]:
            pairs.append({"status": "missing_time"})
            continue
        offset = datetime.fromisoformat(earlier["at"]) + timedelta(days=1) - datetime.fromisoformat(later["at"])
        pairs.append({"status": "ok" if abs(offset) <= timedelta(minutes=15) else "outside_15m",
                      "prior_offset_minutes": offset.total_seconds() / 60})

    latest, series = {}, []
    for key, (position, pool) in current_rows.items():
        volumes, complete = [], []
        for day, rows in zip(days, observations):
            old = rows[key][1] if key in rows else {}
            same_base = relation_id(pool, "base_token") == relation_id(old, "base_token")
            v = number(mapping(old.get("volume_usd")).get("h24")) if same_base else None
            volumes.append(v)
            complete.append(v is not None and (age_minutes(old, day["at"]) or 0) >= 1440)
        multiples = []
        for i, pair in enumerate(pairs):
            comparable = pair["status"] == "ok" and complete[i] and complete[i + 1]
            previous, current_volume = volumes[i:i + 2]
            multiple = float(current_volume / previous) if comparable and previous > 0 else None
            multiples.append(multiple)
            if comparable and i == len(pairs) - 1:
                latest[key] = {"volume": previous, "prior_source": days[i]["source"], "prior_at": days[i]["at"],
                               "prior_time_basis": days[i]["time_basis"], "prior_offset_minutes": pair["prior_offset_minutes"]}
        series.append({"position": position, "network": key[0], "pool_address": pool["address"], "name": pool.get("name"),
                       "volume_usd": [float(v) if v is not None else None for v in volumes],
                       "complete_24h": complete, "volume_multiples": multiples})
    return {"days": days, "pairs": pairs, "pools": series}, latest


def calculate(doc, methods, window=None, prior=None, limit=None, prior_directory=Path("."), current_label="current"):
    invalid = board_error(doc)
    if invalid:
        return invalid
    params = doc["params"]
    requested = window or params.get("duration", "24h")
    if requested not in POOL_WINDOWS:
        return error("invalid_window", "Use 5m, 1h, 6h or 24h.")
    limit = limit if limit is not None else min(params.get("limit", 20), 20)
    if type(limit) is not int or not 1 <= limit <= 20:
        return error("invalid_limit", "Use an integer from 1 to 20.")
    timestamp, basis = observation_time(doc)
    unique, omissions = distinct_pools(doc, limit)
    history, historical = None, {}
    if prior and requested == "24h" and "acceleration" in methods:
        history, historical = daily_volumes(prior, doc, unique, prior_directory, current_label)

    ages = {key: age_minutes(pool, timestamp) for key, (_, pool) in unique.items()}
    windows = [w for w, field in POOL_WINDOWS.items() if MINUTES[field] <= MINUTES[POOL_WINDOWS[requested]]]
    measured = {key: next((w for w in reversed(windows) if age is not None and age >= MINUTES[POOL_WINDOWS[w]]), None)
                for key, age in ages.items()}
    seen_windows = dict.fromkeys(w for w in measured.values() if w)
    matches = []
    coverage = {name: Counter() for name in methods}
    for w in seen_windows:
        field = POOL_WINDOWS[w]
        # Short-window comparisons include all peers covering that window, even older pools screened on a longer one.
        keys = [key for key in unique if ages[key] is not None and ages[key] >= MINUTES[field]]
        rows = []
        for key in keys:
            pos, pool = unique[key]
            volume = number(mapping(pool.get("volume_usd")).get(field))
            source, valuation = screening_valuation(pool)
            rows.append(dict(pool=pool, volumes=mapping(pool.get("volume_usd")), position=pos, volume=volume, valuation=valuation, valuation_source=source,
                             field=field, window=w, ratio=volume / valuation if volume is not None and valuation else None,
                             change=number(mapping(pool.get("price_change_percentage")).get(field), -100),
                             prior_day=historical.get(key) if w == "24h" else None,
                             age_minutes=ages[key]))
        if "turnover" in methods:
            rank_cohort(keys, rows)
        for key, row in zip(keys, rows):
            if measured[key] != w:
                continue
            hits = {}
            for name, evaluate in methods.items():
                status, values = evaluate(row)
                coverage[name][status] += 1
                if values is not None:
                    hits[name] = values
            if hits:
                pool = row["pool"]
                matches.append(dict(position=row["position"], network=pool_network(pool, params),
                                    name=pool.get("name"), window=w, hits=hits))
    missing = sum(w is None for w in measured.values())
    if missing:
        for counts in coverage.values():
            counts["no_complete_window"] = missing
    return {"ok": True, "dataset_id": doc["dataset_id"], "page": params.get("page", 1),
            "ranking_period": params.get("duration", "24h"), "requested_window": requested,
            "observed_at": timestamp, "time_basis": basis, "requested_positions": limit,
            "returned_positions": min(limit, len(doc["result"]["pools"])), "distinct_count": len(unique),
            **({"daily_volume": history} if history is not None else {}),
            "omitted_rows": omissions, "measurement_windows": dict(Counter(w or "unavailable" for w in measured.values())),
            "coverage": coverage, "matches": sorted(matches, key=lambda r: r["position"])}


def main(methods):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("boards", nargs="+", help="Board files or inline receipts, oldest to newest; the last is screened")
    parser.add_argument("--window", choices=POOL_WINDOWS)
    parser.add_argument("--limit", type=int, help="Number of ranked positions in the supplied board to screen")
    parser.add_argument("--prior", action="extend", nargs="+", metavar="FILE",
                        help="Historical inputs in oldest-to-newest order, preceding a single current board")
    args = parser.parse_args()
    if args.prior and len(args.boards) != 1:
        parser.error("Use ordered positional boards, or one current board with --prior.")
    inputs = [*(args.prior or []), *args.boards]
    anchor = args.boards[0]
    directory = Path("/data") if Path("/data").is_dir() else Path(".")
    if not anchor.lstrip().startswith("{") and Path(anchor).parent != Path("."):
        directory = Path(anchor).parent
    try:
        doc = read_input(inputs[-1], directory)
        result = calculate(doc, methods, args.window, inputs[:-1], args.limit, directory,
                           input_label(inputs[-1], len(inputs)))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        result = error("input_read_error", str(exc))
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":"), allow_nan=False))

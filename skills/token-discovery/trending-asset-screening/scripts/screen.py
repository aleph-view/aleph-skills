"""Rank a global search board and compare the last valid observation in its series."""
import argparse
import json
import math
from datetime import datetime, timezone

from skill_inputs import data_directory, read_input

SOURCE = "Major Coin and Altcoin Search Ranking"
DATASET = "market.trending.search"
FORMAT = "trending-asset-screening/v2"
LEGACY_FORMATS = {"trending-asset-screening/v1", "coingecko-trending-screening/v1"}
DEFAULT_SERIES = "global-coin-search"


def number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip().removeprefix("$").replace(",", "")
    try:
        result = float(value)
    except (ValueError, TypeError):
        return None
    return result if math.isfinite(result) else None


def nonnegative(value):
    value = number(value)
    return value if value is not None and value >= 0 else None


def timestamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("Expected a timezone-aware board receipt time")
    return dt.astimezone(timezone.utc)


def parse_board(doc):
    if doc.get("dataset_id") != DATASET or doc.get("params") != {}:
        raise ValueError("Expected the default global trending search board with empty params")
    when = doc.get("observed_at") or doc.get("queried_at") or doc.get("saved_at")
    if not when:
        raise ValueError("The board needs a UTC observation or receipt timestamp")
    stamp = timestamp(when)
    items = doc["result"]["coins"]
    if not isinstance(items, list) or len(items) > 15:
        raise ValueError("Expected the default board of up to 15 coins")
    rows = {}
    ranks = set()
    for position, item in enumerate(items, 1):
        coin = item["id"]
        score = item.get("score")
        if score is not None and type(score) is not int:
            raise ValueError("Invalid trending score")
        rank = score + 1 if score is not None else position if len(items) == 15 else None
        if not isinstance(coin, str) or not coin.strip() or coin in rows:
            raise ValueError("Missing or duplicate coin ID")
        if rank is not None and (rank in ranks or not 1 <= rank <= 15):
            raise ValueError("Invalid or duplicate coin ID or search rank")
        ranks.add(rank)
        data = item.get("data") or {}
        cap = nonnegative(data.get("market_cap"))
        volume = nonnegative(data.get("total_volume"))
        price = nonnegative(data.get("price"))
        change = number((data.get("price_change_percentage_24h") or {}).get("usd"))
        rows[coin] = dict(coin_id=coin, name=item.get("name"), symbol=item.get("symbol"), search_rank=rank,
                          market_cap_rank=item.get("market_cap_rank"), price_usd=price,
                          market_cap_usd=cap, return_24h_pct=change, volume_24h_usd=volume)
    return stamp, sorted(rows.values(), key=lambda row: row["search_rank"] or 16)


def display_limit(value):
    if value == "all":
        return value
    if not value.isdecimal() or int(value) < 1:
        raise argparse.ArgumentTypeError("Use a positive count or all")
    return int(value)


def snapshot(doc, stamp, rows):
    return {"board_receipt": doc.get("result_id"), "observed_at": stamp.isoformat(),
            "retrieved_at": doc.get("queried_at") or doc.get("saved_at"),
            "time_basis": next(k for k in ("observed_at", "queried_at", "saved_at") if doc.get(k)),
            "board": rows}


def complete_board(rows):
    return (len(rows) == 15 and len({row["coin_id"] for row in rows}) == 15
            and {row["search_rank"] for row in rows} == set(range(1, 16)))


def previous_snapshot(report, series):
    if report is None:
        return None
    if report.get("format") == FORMAT:
        if report.get("series_id") != series or report.get("dataset_id") != DATASET:
            raise ValueError("Previous report belongs to a different board or series")
        saved = report["checkpoint"]
        return saved if saved and complete_board(saved["board"]) else None
    if report.get("format") not in LEGACY_FORMATS or series != DEFAULT_SERIES:
        raise ValueError("Unsupported previous report or series")
    if not complete_board(report["board"]):
        return None
    # Older screeners saved the entire board even when they displayed only movers.
    return {"board_receipt": report["board_receipt"], "observed_at": report["observed_at"],
            "time_basis": "legacy_observation_or_receipt",
            "board": [{k: row.get(k) for k in ("coin_id", "symbol", "search_rank", "market_cap_rank",
                      "price_usd", "market_cap_usd", "return_24h_pct", "volume_24h_usd")} for row in report["board"]]}


def same_readings(rows, previous):
    # A fresh receipt alone does not establish that the upstream cache refreshed.
    fields = ("search_rank", "coin_id", "price_usd", "market_cap_usd", "return_24h_pct", "volume_24h_usd")
    def readings(board):
        return [tuple(row.get(k) for k in fields) for row in sorted(board, key=lambda r: r["search_rank"] or 16)]
    return readings(rows) == readings(previous)


def compare(current, previous):
    before = {r["coin_id"]: r["search_rank"] for r in previous["board"]}
    after = {r["coin_id"]: r["search_rank"] for r in current["board"]}
    shared = [{"coin_id": coin, "previous_rank": before[coin], "current_rank": rank,
               "rank_gain": before[coin] - rank if before[coin] and rank else None} for coin, rank in after.items() if coin in before]
    only_now = [coin for coin in after if coin not in before]
    only_before = [coin for coin in before if coin not in after]
    return {"previous_at": previous["observed_at"], "current_at": current["observed_at"],
            "previous_receipt": previous["board_receipt"], "current_receipt": current["board_receipt"],
            "retained": shared, "new_entries": only_now, "exits": only_before,
            "prior_membership_unknown": [], "current_membership_unknown": []}


def screen(doc, mode, previous_report=None, *, series_id=DEFAULT_SERIES, result_limit="all"):
    if not isinstance(series_id, str) or not series_id.strip():
        raise ValueError("Supply a nonempty series identifier")
    failed = bool(doc.get("error")) or doc.get("status") in ("failed", "error")
    # Failed receipts can carry identity and time without a result payload.
    stamp, rows = parse_board({**doc, "result": {"coins": []}} if failed else doc)
    payload = doc.get("result") or {}
    partial = (not complete_board(rows) or doc.get("coverage") == "partial" or doc.get("complete") is False
               or payload.get("coverage") == "partial" or payload.get("complete") is False)
    coverage = "unavailable" if failed else "empty" if not rows else "partial" if partial else "complete"
    current = snapshot(doc, stamp, rows)
    previous = previous_snapshot(previous_report, series_id)
    if previous_report is not None and mode != "scheduled":
        raise ValueError("Comparisons require scheduled mode")
    status = "baseline" if mode == "scheduled" else "ranked"
    if failed:
        status = "failed"
    elif not rows:
        status = "empty"
    elif doc.get("stale") is True or doc.get("status") in ("stale", "expired") or (doc.get("expires_at") and
            timestamp(doc["expires_at"]) <= timestamp(doc.get("saved_at") or doc.get("queried_at") or current["observed_at"])):
        status = "stale"
    elif previous and stamp < timestamp(previous.get("last_read_at", previous["observed_at"])):
        status = "stale"
    elif partial:
        status = "incomplete"
    elif previous:
        last = timestamp(previous.get("last_read_at", previous["observed_at"]))
        same_receipt = current["board_receipt"] is not None and current["board_receipt"] == previous["board_receipt"]
        newer_source_time = current["time_basis"] == previous["time_basis"] == "observed_at" and stamp > last
        if same_readings(rows, previous["board"]) and (same_receipt or not newer_source_time):
            status = "duplicate"
        elif stamp == last or same_receipt:
            status = "conflicting_timestamp"
        else:
            status = "compared"
    comparable = compare(current, previous) if status == "compared" else None
    if comparable and not (comparable["new_entries"] or comparable["exits"]
                           or any(row["rank_gain"] for row in comparable["retained"])):
        status = "unchanged"
    valid = status in ("ranked", "baseline", "compared", "unchanged")
    checkpoint = current if valid else previous
    if status == "duplicate":
        checkpoint = {**previous, "last_read_at": current["observed_at"]}
    displayed = rows if valid or status in ("duplicate", "incomplete") else []
    if result_limit != "all":
        displayed = displayed[:result_limit]
    return {"format": FORMAT, "mode": mode, "series_id": series_id, "dataset_id": DATASET,
            "source_name": SOURCE, "has_rank_changes": status == "compared",
            "selection_basis": "search_rank", "status": status, "result_limit": result_limit,
            "board_receipt": current["board_receipt"], "observed_at": current["observed_at"],
            "time_basis": current["time_basis"], "retrieved_at": current["retrieved_at"],
            "previous_at": previous["observed_at"] if previous else None,
            "previous_retrieved_at": previous.get("retrieved_at") if previous else None,
            "previous_receipt": previous["board_receipt"] if previous else None,
            "previous_time_basis": previous["time_basis"] if previous else None,
            "coverage": coverage,
            "scanned": len(rows), "candidates": [r["coin_id"] for r in displayed],
            "board": rows, "comparisons": comparable, "checkpoint": checkpoint}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board")
    parser.add_argument("--mode", choices=("one_time", "scheduled"), default="one_time")
    parser.add_argument("--previous-report")
    parser.add_argument("--series-id", default=DEFAULT_SERIES)
    parser.add_argument("--result-limit", type=display_limit, default="all")
    parser.add_argument("--direction", choices=("both", "gainers", "decliners"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    doc = read_input(args.board, dataset=DATASET)
    prior = None
    if args.previous_report:
        saved = read_input(args.previous_report, data_directory(args.board))
        if saved.get("source") != "run_python" or saved.get("exit_code") != 0:
            raise ValueError("Supply a successful report from the same series")
        prior = json.loads(saved["result"]["stdout"])
    report = screen(doc, args.mode, prior, series_id=args.series_id, result_limit=args.result_limit)
    print(json.dumps(report, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()

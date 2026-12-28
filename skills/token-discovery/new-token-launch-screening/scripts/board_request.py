"""Build one Megafilter request for the requested launch horizon."""
import argparse
import json

DATASET = "onchain:pools:filter"
TREND_BY_MINUTES = {5: "m5_trending", 60: "h1_trending", 360: "h6_trending", 1440: "h24_trending"}
SORTS = (*TREND_BY_MINUTES.values(), "pool_created_at_desc")
FLOORS = ("h24_volume_usd_min", "fdv_usd_min", "holder_count_min", "buys_min")


def board_sort(hours, sort=None):
    if not 0 < hours <= 24:
        raise ValueError("Use a positive age limit of at most 24 hours")
    if sort is not None:
        if sort not in SORTS:
            raise ValueError("Unsupported launch board sort")
        return sort
    age_minutes = hours * 60
    nearest = min(TREND_BY_MINUTES, key=lambda minutes: (abs(minutes - age_minutes), minutes))
    return TREND_BY_MINUTES[nearest]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=24, help="Maximum pool age in hours, including fractions")
    parser.add_argument("--sort", choices=SORTS)
    parser.add_argument("--page", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--chain", choices=["ethereum", "base", "bsc", "arbitrum", "solana"])
    parser.add_argument("--h24-volume-usd-min", type=float)
    parser.add_argument("--fdv-usd-min", type=float)
    parser.add_argument("--holder-count-min", type=int)
    parser.add_argument("--buys-min", type=int)
    args = parser.parse_args()
    params = dict(pool_created_hour_max=args.hours, sort=board_sort(args.hours, args.sort),
                  page=args.page, include="base_token,quote_token")
    if args.chain:
        params["networks"] = "eth" if args.chain == "ethereum" else args.chain
    for key in FLOORS:
        value = getattr(args, key)
        if value is not None:
            if value < 0:
                parser.error(f"{key} must be non-negative")
            params[key] = value
    print(json.dumps(dict(method="rest", dataset_id=DATASET, params=params, as_file=True), allow_nan=False))

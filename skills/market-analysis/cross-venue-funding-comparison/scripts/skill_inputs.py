"""Read a Skill argument from memory or from an L3 snapshot."""
import json
import re
from pathlib import Path


# Shared by service lookups and Skills replaying snapshots recorded before the rename.
DATASET_ALIASES = {
    # Onchain IDs published before folder-based naming.
    "dex.holder.count_history": "onchain:holders:count_history",
    "dex.market.categories": "onchain:categories:categories",
    "dex.market.dexes": "onchain:search_id_map:dexes",
    "dex.market.networks": "onchain:search_id_map:networks",
    "dex.market.new_pools": "onchain:new_trending_pools:new_pools",
    "dex.market.new_pools_all": "onchain:new_trending_pools:new_pools_all",
    "dex.market.search_pools": "onchain:search_id_map:search_pools",
    "dex.market.trending": "onchain:new_trending_pools:trending",
    "dex.market.trending_pools": "onchain:new_trending_pools:trending_pools",
    "dex.market.trending_pools_all": "onchain:new_trending_pools:trending_pools_all",
    "dex.market.trending_search_pools": "onchain:new_trending_pools:trending_search_pools",
    "dex.pool.by_category": "onchain:categories:by_category",
    "dex.pool.filter": "onchain:pools:filter",
    "dex.pool.info": "onchain:pools:info",
    "dex.pool.info_batch": "onchain:pools:info_batch",
    "dex.pool.liquidity_events": "onchain:trades_liquidity_events:liquidity_events",
    "dex.pool.ohlcv": "onchain:charts:pool_ohlcv",
    "dex.pool.token_metadata": "onchain:pools:token_metadata",
    "dex.pool.top_by_dex": "onchain:pools:top_by_dex",
    "dex.pool.top_by_network": "onchain:pools:top_by_network",
    "dex.pool.top_by_token": "onchain:pools:top_by_token",
    "dex.token.authority_status": "onchain:tokens:authority_status",
    "dex.token.holder_snapshot": "onchain:holders:holder_snapshot",
    "dex.token.info": "onchain:tokens:info",
    "dex.token.main_pool": "onchain:pools:main_pool",
    "dex.token.market_data": "onchain:tokens:market_data",
    "dex.token.market_data_batch": "onchain:tokens:market_data_batch",
    "dex.token.market_data_multi": "onchain:tokens:market_data_multi",
    "dex.token.metadata": "onchain:tokens:metadata",
    "dex.token.ohlcv": "onchain:charts:token_ohlcv",
    "dex.token.opening_holders": "onchain:holders:opening_holders",
    "dex.token.prices": "onchain:price:prices",
    "dex.token.prices_multi": "onchain:price:prices_multi",
    "dex.token.recent_metadata": "onchain:tokens:recent_metadata",
    "dex.token.security": "onchain:tokens:security",
    "dex.token.top_holders": "onchain:holders:top_holders",
    "dex.token.top_traders": "onchain:trades_liquidity_events:top_traders",
    "dex.trade.pool_trades": "onchain:trades_liquidity_events:pool_trades",
    "dex.trade.pool_trades_range": "onchain:trades_liquidity_events:pool_trades_range",
    "dex.trade.token_trades": "onchain:trades_liquidity_events:token_trades",
    "dex.trade.token_trades_range": "onchain:trades_liquidity_events:token_trades_range",
    "dex.wallet.balances": "onchain:wallets:balances",
    "dex.wallet.pnl": "onchain:wallets:pnl",
    "dex.wallet.trades": "onchain:wallets:trades",
    "dex.wallet.transfers": "onchain:wallets:transfers",
    # Earlier DEX statement aliases.
    "dex.market.prior_buyers": "dex.trade.prior_buyers",
    "dex.market.wallet_series": "dex.trade.wallet_series",
    "dex.token.owner_balance_history": "dex.holder.owner_balance_history",
}


def canonical_dataset_id(dataset_id):
    return DATASET_ALIASES.get(dataset_id, dataset_id) if isinstance(dataset_id, str) else dataset_id


def data_directory(primary):
    return Path("/data") if primary.startswith("{") else Path(primary).parent


def read_input(value, directory=None, dataset=None):
    if value.startswith("{"):
        doc = json.loads(value)
        if doc["result_id"] is not None:
            raise ValueError("An inline result cannot claim a saved result_id")
    else:
        if directory is None:
            path = Path(value)
        else:
            if not re.fullmatch(r"[0-9a-f]{32}", value):
                raise ValueError("Expected an L3 result_id or inline result")
            path = directory / (value + ".json")
        doc = json.loads(path.read_bytes())
        if doc["result_id"] != path.stem:
            raise ValueError("Snapshot result_id does not match its filename")
    if dataset is not None and canonical_dataset_id(doc.get("dataset_id")) != canonical_dataset_id(dataset):
        raise ValueError(f"Expected {dataset} input")
    return doc

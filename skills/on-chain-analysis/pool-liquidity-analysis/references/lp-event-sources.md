# LP event sources for a selected pool

Carry the network, pool address or pool ID, DEX ID and token relationships from the same GeckoTerminal row. For a directly supplied pool, resolve these fields on its chain first. Confirm the pool's on-chain asset order and decimals. For example, Ethereum's USDC/WETH 0.05% pool reports USDC as token0 even when GeckoTerminal displays WETH first.

## Source by time window

Use the Bitquery realtime table for the selected chain.

| Chain | Table | Recent window | Pool activity to count |
| --- | --- | --- | --- |
| Solana | `data:l4:bitquery.Solana.DEXPools` | 12 hours | Filter by pool, program and successful LP instructions. Read each asset's change for the matched deposit or withdrawal. |
| Supported EVM networks | `data:l4:bitquery.EVM.DEXPoolEvents` for pool actions, `data:l4:bitquery.EVM.Events` for decoded principal | Use Bitquery for the most recent 24 hours | For an indexed V2/V3 pool, filter on the pool and group Mint and Burn by signature. For actual amounts or signed actions, use the contract events. For a shared manager also match the pool ID. |


## Recent EVM pool reads

For an indexed Uniswap V3 pool, query `DEXPoolEvents` with `PoolEvent.Pool.SmartContract`, `Block.Time` and `Log.Signature.Name` in `["Mint", "Burn"]`. Select `Log { Signature { Name } } count` for one count per action. `PoolEvent.Liquidity.AmountCurrencyA/B` are reserve levels. For gross principal by asset, read `amount0` and `amount1` from `EVM.Events.Arguments` for positive `amount` on the same pool and interval. For a protocol outside the pool index or a discrepancy in counts, use the protocol's decoded LP events to establish the totals. The 24-hour cutoff is the workflow window for this paired read. [Bitquery pool event semantics](https://docs.bitquery.io/docs/cubes/evm-dexpool/)

Read each source aggregate once. For overlapping raw EVM event pages, identify a repeated receipt log by chain, transaction hash and `LogHeader.Index` (the receipt log index). `Log.Index` alone can repeat within a transaction. On Solana use the signature and instruction/event coordinates to reconcile overlapping rows. Two different LP actions in the same transaction each count.

# Historical liquidity reads

## EVM

Use a JSON object for `--scope`. A minimal event scope for a verified v3 pool is:

```json
{"network":"ethereum","version":"v3","pool":"0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640","reference_block":22000040,"target_block":22000050}
```

Run `liquidity.py` with `--scope <json> --lp-only --prepare events`, submit the prepared request, then repeat with `--lp-only` and its result ID, omitting `--prepare events`. The resulting filter covers blocks 22,000,041 through 22,000,050. If the provider caps ranges, add `--blocks FIRST LAST` during preparation for each adjacent inclusive slice. Pass additional receipts through `--receipt-ids`. Preserve `complete`, `missing_log_ranges`, `observed` and `evidence`. An endpoint failure without a receipt gives unavailable coverage.

For state and depth, include ordered currency addresses `token0`, `token1` and the subject `token`. Supply integer `fee` for v3/v4. v4 uses the 32-byte pool ID as `pool` plus `hooks`, `tick_spacing` and `initialization_block` for identity. A USD comparison uses `usd_feeds` keyed by currency address, each with verified feed `address` and `max_age_seconds`. Identify the proxy when using ETH/USD for WETH. Use `--reserves-only --prepare all` for quantity comparisons and retain `--reserves-only` during analysis. For depth and attribution use `--prepare identity`, `--prepare reference`, `--prepare target` and, for events, `--prepare events`. Submit the distinct emitted requests at the pinned blocks and pass their receipts to the same script with no preparation flag. Inspect `reference`, `target`, `change`, `flows`, `evidence` and `gaps`. Request `--summary` only when individual event rows are unnecessary.

For migration retain each pool's full successful analysis with `run_python(..., as_file=true)`. Pass the source analysis as `result_id` to `migration.py` with `--destination <destination analysis ID> --prepare`. Submit the returned transaction-receipt requests, rerun without `--prepare` and supply their IDs via `--receipt-ids`. Compare only verified pools over the same blocks. The script verifies direct v2/v3 transfers. v4 settlement and routed or cross-transaction flows need separately traced transfers. [Uniswap reserve basis](https://developers.uniswap.org/docs/protocols/v4/guides/reading-pool-reserves) · [Chainlink round fields](https://docs.chain.link/data-feeds/api-reference)

## Solana

Run `pumpswap.py` with `--pool <verified pool> --unit slot --start <first> --end <last> --prepare`, or choose `time` with integer Unix seconds. Both endpoints are inclusive. Each prepared page requests finalized successful transactions with full instruction records. Follow `result.page[0].next_cursor` with `--prepare --cursor <cursor>` and the same scope. Once the cursor ends, analyze with the first page as `result_id`, the remaining IDs in page order via `--receipt-ids`, and no prepare flag. Examine `complete`, `transactions_with_incomplete_instructions`, `observed_counts`, `events` and `evidence`. A missing inner-instruction record or unfetched page leaves the full count open. Program instruction limits cannot substitute for amounts in the corresponding settlement event. [PumpSwap instruction and event layouts](https://github.com/pump-fun/pump-public-docs/blob/main/idl/pump_amm.json)

## Additional historical questions

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Current venue comparison | Where is this token's liquidity? | Compare the observed USD amounts for distinct pools on the requested network at the same capture. State how far the cursor was followed. | Identify the largest measured venues. An omitted page or unknown amount limits ranking and totals. |
| Reserve and depth change | Did reserves or near-price depth shrink? | Compare each asset's quantity or fee-free input to its adjacent tick at both cutoffs. Use the same protocol basis and report both tick intervals. | A price moving within a tick band can change depth with unchanged active liquidity. v3 custody includes fees, v4 core principal excludes them. |
| Value and flow attribution | Did the dollar decline reflect withdrawals or price moves? | Split the two-asset USD change into quantity and repricing effects. Compare native balance changes with LP cash and swap deltas and report residuals. | A negative quantity effect can reflect the change in asset mix from swaps. Event evidence identifies the LP component. |
| Direct migration | Did capital move to a named destination? | Look for a withdrawal and addition in the same transaction and a matching direct transfer with the same asset and amount. | State the verified amount per asset. Opposite reserve changes or coincident LP events alone establish a candidate. |

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Current liquidity | `pools[].liquidity_usd` | Decimal USD estimate per pool at capture. A null prevents a complete total. |
| Derived | Change in asset quantity | For each token, decode balances from `calls[].return_data` at both cutoffs, then compute `(closing_raw − opening_raw) / 10^decimals`. | Units of each asset. v2 uses getReserves, v3 uses balanceOf, v4 uses the first two ReservesLens core-amount words. |
| Derived | USD quantity and repricing effects | `Σ (q_close − q_open) × p_open` and `Σ q_close × (p_close − p_open)`; q is the decoded quantity, p is latestRoundData.answer / 10^feedDecimals at that cutoff. | USD. The sum equals closing value less opening value when both assets and fresh feeds cover both cutoffs. |
| Derived | LP events and net cash | Decode `logs[].log.topics` and `.data` by version. v2 cash = Mint amounts − Burn amounts. v3 cash = Mint amounts − Collect amounts. Count positive v3 Burn separately as position removal. v4 counts the sign of ModifyLiquidity.liquidityDelta. | Counts, token base units or v4 liquidity units. A v3 Collect can include fees and principal. |
| Derived | PumpSwap deposits and withdrawals | Match program, pool account and action in `transactions[].transaction.message.instructions` or `meta.innerInstructions`. Read each unique matched program event's actual base and quote amounts and scale by mint decimals from `meta.preTokenBalances` or `meta.postTokenBalances`. | Counts and token quantities per instruction. An unmatched event can preserve the action count but leave settlement unknown. |
| Derived | Local input depth | From `calls[].return_data` decode active liquidity L, sqrtPriceX96 and tick spacing. Let s = sqrtPriceX96 / 2^96 and a,b = 1.0001^(boundary tick / 2). Inputs to adjacent boundaries are `L × (1/a − 1/s) / 10^decimals0` and `L × (b − s) / 10^decimals1`. | Fee-free local input in token0 and token1 units at the quoted tick interval. |
| Derived | Unexplained reserve movement | For v2/v3, `closing_raw − opening_raw − (net_lp_cash_raw + swap_net_raw + flash_net_raw − protocol_out_raw)` for each asset, using the decoded interval logs. | Raw token units remaining after reconciliation. Keep the residual unattributed. |

> **Note** Use asset order from the verified pool key. Check the dated block headers and feed round at each cutoff. A missing or stale feed leaves USD attribution unknown while native quantities can remain measurable. Matching reserves at two cutoffs do not establish an absence of intervening activity. The depth computation covers the adjacent tick-spacing band, assumes core accounting and excludes fees.

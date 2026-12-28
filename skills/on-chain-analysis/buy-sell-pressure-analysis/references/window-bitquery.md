# One UTC window on Bitquery

Load `data:l4:bitquery.Trading.Trades`. Select a completed UTC window in rolling coverage. Substitute the network and target address with provider spelling. Apply any verified pool or fungible-spot venue filter to both selections. For a shared pool contract use the protocol-specific pool ID.

```graphql
query WindowSteps($network: String!, $token: String!, $families: [String!]!, $t0: DateTime!, $t1: DateTime!) {
  Trading {
    control: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $t0, before: $t1}}
      any: [{Pair: {Token: {Address: {is: $token}}}},
            {Pair: {QuoteToken: {Address: {is: $token}}}}]
    }) { steps: count }
    rows: Trades(limit: {count: 2000}, where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $t0, before: $t1}}
      any: [{Pair: {Token: {Address: {is: $token}}}},
            {Pair: {QuoteToken: {Address: {is: $token}}}}]
    }) {
      Block { Time }
      Side
      TradeIndex
      TransactionHeader { Hash }
      Trader { Address }
      Pair { Token { Address Id } QuoteToken { Address Id }
             Market { ProtocolFamily Protocol } Pool { Id Address } }
      Amounts { Base Quote }
      AmountsInUsd { Quote }
      copies: count
    }
  }
}
```

```json
{"network":"Ethereum","families":["Uniswap","PancakeSwap","Curve","Balancer","Dodo"],"token":"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2","t0":"2026-11-27T12:00:00Z","t1":"2026-11-27T12:05:00Z"}
```

Use `query_data(method="graphql", query=…, variables=…, as_file=true)`. The sample spans five named DEX families. Replace the family list with the verified spot scope on the requested chain. For a token-wide request first enumerate observed families over the same bounds. Reuse the control selection, remove the family predicate and request `Pair { Market { ProtocolFamily Protocol } }` alongside `steps: count`. Read every group and verify which families represent fungible spot markets before running the filtered query. Report unidentified venues and excluded markets separately. The feed can include NFT and prediction markets. The sample dates expire.

The sum of `copies` must equal the raw control before deduplication. If capped, split the interval into disjoint half-open slices and recheck each slice. Use the transaction hash and execution index within the chain to identify distinct legs. Keep one copy per verified leg. If copies of a key disagree on direction, quantities or market, resolve against the source or report the ambiguity. When the live schema lacks TradeIndex, omit that field and check the provider's fallback key (transaction hash, trader, side, base amount) against pool and leg amounts. Unresolved identity collisions limit exact counts and volume. Never collapse a whole routed transaction into one trade. Keep the raw, duplicate and retained step counts. Reconcile distributions to the retained side totals. For high-volume reads, the interval and wallet aggregate examples yield indexed estimates unless deduplication is established for that window.

Match the target on exactly one leg. For the base token use Buy/Sell as supplied and Base/Quote as target/counter quantities. For the quote token reverse both. Preserve unclassified directions. Use one positive AmountsInUsd.Quote per retained leg for USD and both positive decimal leg amounts for execution price. Count each address once per side. Group by verified ProtocolFamily and by the opposite Token.Id or QuoteToken.Id (covers native assets with an empty address). Use a verified pool ID or a verified unique pool address. Keep unknown keys in the appropriate coverage totals.

Bitquery describes indexed duplicates, non-DEX markets and the distinction between quote-leg USD and modeled price in its [trade field documentation](https://docs.bitquery.io/docs/trading/crypto-trades-api/trades-api/).

# Interval comparison with Bitquery

Load `data:l4:bitquery.Trading.Trades`. This example compares two five-minute windows for WETH on Ethereum across five named spot DEX families. Replace the token and four UTC endpoints with a token and two disjoint intervals inside the current rolling window. The recorded dates expire as the window advances. Select the verified spot families for the requested market and reuse the list in every alias and historical window. Aggregates count indexed rows. For distinct executed-leg values use the deduplicated single-window example on both intervals. For a specified pool, add its verified Pool.Address or Pool.Id to the Pair predicate in every selection, including the controls. Use the protocol-specific ID for a shared pool contract.

```graphql
query CompareIntervals($network: String!, $token: String!,
                       $families: [String!]!, $r0: DateTime!, $r1: DateTime!, $t0: DateTime!, $t1: DateTime!) {
  Trading {
    reference_all: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $r0, before: $r1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}}
        {Pair: {QuoteToken: {Address: {is: $token}}}}
      ]
    }) { steps: count }
    reference_buy: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $r0, before: $r1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}, Side: {is: "Buy"}}
        {Pair: {QuoteToken: {Address: {is: $token}}}, Side: {is: "Sell"}}
      ]
    }) { steps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
        usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}}) }
    reference_sell: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $r0, before: $r1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}, Side: {is: "Sell"}}
        {Pair: {QuoteToken: {Address: {is: $token}}}, Side: {is: "Buy"}}
      ]
    }) { steps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
        usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}}) }
    target_all: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $t0, before: $t1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}}
        {Pair: {QuoteToken: {Address: {is: $token}}}}
      ]
    }) { steps: count }
    target_buy: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $t0, before: $t1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}, Side: {is: "Buy"}}
        {Pair: {QuoteToken: {Address: {is: $token}}}, Side: {is: "Sell"}}
      ]
    }) { steps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
        usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}}) }
    target_sell: Trades(where: {
      Pair: {Market: {Network: {is: $network}, ProtocolFamily: {in: $families}}}
      Block: {Time: {since: $t0, before: $t1}}
      any: [
        {Pair: {Token: {Address: {is: $token}}}, Side: {is: "Sell"}}
        {Pair: {QuoteToken: {Address: {is: $token}}}, Side: {is: "Buy"}}
      ]
    }) { steps: count priced: count(if: {AmountsInUsd: {Quote: {gt: 0}}})
        usd: sum(of: AmountsInUsd_Quote, if: {AmountsInUsd: {Quote: {gt: 0}}}) }
  }
}
```

Variables for the recorded example:

```json
{
  "network": "Ethereum",
  "families": ["Uniswap", "PancakeSwap", "Curve", "Balancer", "Dodo"],
  "token": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
  "r0": "2026-11-27T11:55:00Z",
  "r1": "2026-11-27T12:00:00Z",
  "t0": "2026-11-27T12:00:00Z",
  "t1": "2026-11-27T12:05:00Z"
}
```

Submit the document and variables with `query_data(method="graphql", query=…, variables=…)`. Read each `<period>_<side>` alias in `data.Trading` as a row with `period`, `side`, `steps`, `priced` and `usd`. Keep `<period>_all` as a count control. Reconcile buy and sell counts to it before interpreting the share. Treat `usd` as unknown when `steps > 0` and `priced = 0`, even if the sum returns zero.

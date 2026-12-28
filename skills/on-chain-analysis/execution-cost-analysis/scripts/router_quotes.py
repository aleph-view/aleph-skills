"""Normalize quote-only provider responses for Aleph queries and local Skill inputs."""
from datetime import datetime, timezone
import re


def quote_row(params, tokens, amount_in, amount_out, *, evm=False):
    expected = [params["token_in"], params["token_out"]]
    actual = list(tokens)
    if evm:
        expected = [s.lower() for s in expected]
        actual = [s.lower() for s in actual]
    if actual != expected or amount_in != params["amount_in_raw"]:
        raise ValueError("Provider quote does not match the requested pair and input amount.")
    if not isinstance(amount_out, str) or not re.fullmatch(r"[1-9][0-9]*", amount_out):
        raise ValueError("Provider did not return a positive quoted output.")
    return dict(observed_at=datetime.now(timezone.utc).isoformat(), token_in=tokens[0], token_out=tokens[1],
                amount_in_raw=amount_in, amount_out_raw=amount_out)


def normalize_kyber(params, body):
    if body.get("code") != 0:
        raise ValueError("KyberSwap returned a route error.")
    r = body["data"]["routeSummary"]
    row = quote_row(params, (r["tokenIn"], r["tokenOut"]), r["amountIn"], r["amountOut"], evm=True)
    # Quote evidence only. Some venue-specific extras contain RFQ order payloads.
    fields = ("pool", "exchange", "poolType", "tokenIn", "tokenOut", "swapAmount", "amountOut")
    route = [[{k: hop[k] for k in fields if k in hop} for hop in group] for group in r["route"]]
    if not route or any(not group for group in route):
        raise ValueError("KyberSwap returned no swap route.")
    row.update(provider="KyberSwap", network=params["network"], route=route, route_id=r.get("routeID"),
               provider_timestamp=r.get("timestamp"), gas_usd=r.get("gasUsd"), gas_units=r.get("gas"),
               l1_fee_usd=r.get("l1FeeUsd"), input_usd=r.get("amountInUsd"), output_usd=r.get("amountOutUsd"),
               extra_fee=r.get("extraFee"), router_address=body["data"].get("routerAddress") or r.get("routerAddress"))
    return {"quotes":[row]}


def normalize_jupiter(params, r):
    if (r.get("error") or r.get("errorCode") or r.get("errorMessage") or r.get("swapMode") != "ExactIn"
            or r.get("transaction") or r.get("taker")):
        raise ValueError("Expected a successful quote-only exact-input response.")
    row = quote_row(params, (r["inputMint"], r["outputMint"]), r["inAmount"], r["outAmount"])
    if not r.get("routePlan"):
        raise ValueError("Jupiter returned no swap route.")
    minimum = r.get("otherAmountThreshold")
    if minimum is not None and (not isinstance(minimum,str) or not re.fullmatch(r"[0-9]+",minimum)
                                or int(minimum) > int(row["amount_out_raw"])):
        raise ValueError("Inconsistent quote minimum.")
    row.update(provider="Jupiter", network="solana", route=r["routePlan"], router=r.get("router"), min_out_raw=minimum,
               slippage_bps=r.get("slippageBps"), provider_price_impact=r.get("priceImpact"),
               provider_price_impact_pct_field=r.get("priceImpactPct"), input_usd=r.get("inUsdValue"),
               fee_bps=r.get("feeBps"), fee_mint=r.get("feeMint"), platform_fee=r.get("platformFee"),
               output_usd=r.get("outUsdValue"), signature_fee_lamports=r.get("signatureFeeLamports"),
               priority_fee_lamports=r.get("prioritizationFeeLamports"), rent_fee_lamports=r.get("rentFeeLamports"))
    return {"quotes":[row]}

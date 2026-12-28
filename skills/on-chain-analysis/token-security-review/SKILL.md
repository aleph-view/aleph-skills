---
name: token-security-review
description: Check GoPlus reports for supply, ownership and transfer risks on Solana,
  TRON and supported EVM mainnets. Explain the holder impact of each reported control
  and compare dated observations when available.
metadata:
  id: skill:token-security-review
  version: 3.0.2
  category: On-chain Analysis
---

# Token Security Review

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Answer whether a token's supply can expand, who can freeze an account, and which controls may restrict buying, selling or transferring. Lead with the reported control that matters most to the holder and give the evidence time.

### Applicability and Scope

Use GoPlus Free for the current contract or mint. The dataset covers Solana, TRON and the EVM mainnets in its network list. A broad safety question calls for the supply, privileged roles, transfer restrictions and fees applicable to that chain. A question about one permission needs only the relevant fields and their coverage.

### Research Subject

Review one token on one mainnet per observation. Resolve a symbol or pool to the full token address first. Preserve Base58 case on Solana and TRON. On Solana, a mint authority can increase supply, a freeze authority can freeze individual token accounts, and an update authority can alter metadata. Identify each role separately.

### Input Parameters

Supply the mainnet slug, token address and a fresh observation UUID. Reuse the UUID when retrying a failed request. For a historical question, use a dated GoPlus receipt for the same chain and token. A current scan supplies evidence for its observation time only.

### Capability Limits

GoPlus reports detected capabilities and simulated trading restrictions. A reported permission alone cannot establish that someone exercised it, that a specific wallet was blocked, or that a sale will settle. Proxy contracts and unverified source code can limit inspection. The scan supplies individual findings. An overall numerical safety score or safety guarantee cannot be derived from the flag count.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:tokens:security_scan` | Current Token Permissions and Transfer Risks | GoPlus flags, authorities, fee settings and partial-response indicator | `network` is a mainnet slug, `token_address` is the full contract or mint, `observation_id` is a UUID | One GoPlus observation for one token and chain at one UTC time |

Load `load_resource(id="data:onchain:tokens:security_scan")` for current network coverage and pricing. The primary free quota belongs to the provider. Aleph charges for a new observation. On eligible networks a quota shortfall can trigger a higher-priced fallback automatically. Verify the maximum applicable charge is authorized before submitting. If eligibility is unclear, budget for the fallback or use an existing matching receipt. Never treat an alternate provider's fields as GoPlus findings.

Call `query_data(method="rest", dataset_id="data:onchain:tokens:security_scan", params={"network":network,"token_address":address,"observation_id":observation_uuid}, presentation="saved")`. Supply a separate UUID `request_id` for billed MCP reads. Keep the saved `result_id` and check the report's provider, network, token address and observation time.

A completed UUID replays its original snapshot. When GoPlus marks a report partial and the requested field is missing, preserve that receipt. For a fresher reading, GoPlus suggests waiting about 15 seconds, then querying with a **new** observation UUID. A temporary rate limit can be retried with the same observation UUID after it resets. If the free allowance is exhausted or the token has no report, give the coverage gap for that token. [GoPlus status codes](https://docs.gopluslabs.io/reference/api-status-code)

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Supply and ownership powers | `F.is_mintable`, `F.owner_address`, `F.hidden_owner`, `F.can_take_back_ownership`, `F.owner_change_balance` | Separate the detected capability from its controller. An owner address alone does not identify the minter. |
| Native | Trading and transfer restrictions | `F.is_honeypot`, `F.cannot_buy`, `F.cannot_sell_all`, `F.transfer_pausable`, `F.is_blacklisted`, `F.trading_cooldown` | A restriction on selling the entire balance can still permit a partial sale. Pausing and blacklisting flags describe contract capabilities. |
| Native | Inspection and trading coverage | `F.is_proxy`, `F.is_open_source`, `F.is_in_dex`, `R.partial` | Use these fields to qualify missing permission, simulated-sale or tax results. A complete provider response can still omit individual flags. |
| Derived | EVM or TRON buy and sell taxes | For each valid numeric ratio, `100 × F.buy_tax` or `100 × F.sell_tax`. Read `F.slippage_modifiable` and `F.personal_slippage_modifiable` for mutability. | Percent for the reported trade direction. An empty string is unknown. Distinguish tax settings from slippage tolerance. |
| Native | Solana authorities | `F.mintable` and `F.freezable` each carry `status` and `authority[].address`. `F.metadata_mutable` carries `status` and `metadata_upgrade_authority[].address`. | Give the status and the address for each requested role. A missing address with an enabled status leaves the controller unknown. |
| Native | Solana transfer restrictions | `F.non_transferable`, `F.default_account_state`, `F.default_account_state_upgradable`, `F.balance_mutable_authority`, `F.transfer_hook`, `F.transfer_hook_upgradable`, `F.closable` | Default state 2 means new token accounts start frozen. A transfer hook invokes another program whose behavior needs separate evidence. |
| Derived | Solana transfer fee | Divide `F.transfer_fee.current_fee_rate.fee_rate` by 100 for percent. Read `scheduled_fee_rate` with its activation epoch and `F.transfer_fee_upgradable` for authority. | Report current and scheduled rates separately. Preserve the maximum fee as a separate raw amount. |

> **Note** `R = result.reports[0]` and `F = R.fields`. For documented binary flags, compare the GoPlus values `"1"` and `"0"` explicitly. Omitted keys, nulls, blank tax strings and undocumented values leave that finding unknown. Interpret structured fields by their own schema. An empty fee object supplies no rate. [Contract fields](https://docs.gopluslabs.io/reference/response-details) · [Solana fields](https://docs.gopluslabs.io/reference/response-detail-1)

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Inspect a contract restriction | Could the holder buy, sell or transfer? | Read the directional restriction, taxes, mutability flags and source/proxy coverage together. | State which action GoPlus flagged and what remains unknown. Report a honeypot detection as a provider finding. A negative detection does not prove sellability at a specific amount. |
| Identify privileged roles | Who could change supply, balances, metadata or transfers? | Read each chain's capability and matching authority address when present. Compare role status and address within the same report. | If they conflict, quote both and leave the controller unresolved. Name the affected action, asset or token account. |
| Compare dated observations | Was a specific permission reported differently over time? | Match the GoPlus source, network, full token address and field meaning. Compare UTC observation times and explicit values. | Two compatible observations can bracket a reported difference. A missing value in either snapshot leaves the change unknown. |

## 4. Result Delivery

**Result.** Give the network, token address, and the material finding first. Describe the holder consequence, the authority when reported and any unresolved check that affects the answer. For example, a proxy flag of `"1"` with an omitted mint flag means GoPlus identified a proxy and left mintability unknown.

**Rationale.** Cite the full result ID, GoPlus observation time in UTC and exact fields supporting the result. Label partial reports and distinguish recorded permissions, trading simulations and historical evidence.

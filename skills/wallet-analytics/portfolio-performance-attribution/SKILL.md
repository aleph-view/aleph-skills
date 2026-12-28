---
name: portfolio-performance-attribution
description: Attribute reported lifetime wallet PnL on one EVM network to realized
  and unrealized components. Identify visible token gains, losses and any gap to the
  reported totals.
metadata:
  id: skill:portfolio-performance-attribution
  version: 1.2.1
  category: Wallet Analytics
---

# Portfolio Performance Attribution

## 1. Definition

### Core Capability and Objective

How much profit or loss is reported as realized and unrealized? Which observed token positions contribute most to each amount, and what remains unattributed?

### Applicability and Scope

Use for a named public wallet and one EVM network. A lifetime trading summary can answer questions about reported trading performance. Explaining a change in wealth over dates requires independently valued opening and closing positions and verified net external capital.

### Research Subject

One wallet and network, a reported all-time total and a page of token contributions. Match token rows by full contract and network. The same ticker can identify different assets. Keep wallet identity separate from beneficial ownership.

### Input Parameters

Use `--member NETWORK:ADDRESS` such as `eth:<wallet>`. Choose page size and the requested sort field. The default sort is descending realized PnL. A page selected this way need not contain the largest unrealized gain or loss across all holdings. There is no time-range input.

### Capability Limits

The available history can omit trades and acquisition costs. The source does not establish external deposits, withdrawals, historical net assets, exact opening basis, tax treatment or complete fees. A seven-day profit, return, drawdown or funding bridge cannot be derived from lifetime totals.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:wallets:pnl` | PnL by Wallet Address | Lifetime wallet and network totals with paginated token contributions | address, networks, sort, page and per_page | One reported token result per network with separate totals |

Use `search_datasets` and `load_resource` with `data:onchain:wallets:pnl` to check contract, cost and access. Reuse a saved page with the correct scope when available. Otherwise use an authorized `query_data` read with method `rest`, presentation `saved`, one EVM address and one network such as `eth`. Keep the original request with its sort and page. Inspect the full saved result with `read_result` before considering another paid page.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Wallet totals | summary[].total_realized_pnl_usd and total_unrealized_pnl_usd | Signed USD across all available history on the requested network |
| Native | Network controls | networks[].realized_pnl_usd and unrealized_pnl_usd | USD to compare against the corresponding single-network summary |
| Native | Token contribution | token_stats[].realized_pnl_usd and unrealized_pnl_usd | Signed USD per contract, with each component assessed separately |
| Derived | Visible subtotal | Sum known component amounts for unique, identified contract rows on the page | Signed USD, excluding missing results and unidentifiable rows |
| Derived | Unattributed balance | Reported wallet component less corresponding visible subtotal | Signed USD across unobserved rows and possible discrepancies |
| Derived | Combined reported result | Sum the two wallet components only when both are available | USD on the source's lifetime basis |

> **Note** An unavailable component stays unknown. Preserve actual zeros, report missing marks and compare received rows with `summary[].total_tokens`. Never add token rows, network totals and wallet totals to one another. Even an exact reconciliation cannot establish complete cost coverage.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:portfolio-performance-attribution/scripts/bridge.py` | Compare lifetime wallet and network totals, identify observed contributors and reconcile signed component gaps. |

> **Note** Use `run_python` with this `script_path`, the saved `result_id` and args `["--member","eth:<wallet>"]`. Locally use `aleph skill run portfolio-performance-attribution bridge.py results/<result_id>.json --member eth:<wallet>` with the actual saved ID and full address. Dollar amounts are decimal strings.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Component split | Are realized gains offset by open losses? | Compare signed lifetime realized and unrealized totals in the same network scope | Unrealized marks may change. A sum of the two has no cash-flow or period-return interpretation. |
| Token attribution | Which visible positions contribute most? | Compare positive and negative amounts separately by exact token ID for each component | Rank the received page only. Null cost or missing price information can change the comparison. |
| Reconciliation | Do the rows explain the totals? | Check network against wallet totals and subtract the visible signed subtotal from each | A gap may reflect pagination, missing marks or inconsistent data. Do not assign it to deposits, fees or omitted tokens without evidence. |

## 4. Result Delivery

**Result.** Give the all-time figures, strongest visible positive and negative contributors, received and matching counts, missing components and residuals. State the exact scope of the analysis.

**Rationale.** Cite the wallet, network, token addresses, saved result, retrieval time and sort order. Keep retrieval time distinct from an undocumented valuation time. Identify missing dated valuations or external flows when a period return was requested.

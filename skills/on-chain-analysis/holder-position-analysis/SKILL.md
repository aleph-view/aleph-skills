---
name: holder-position-analysis
description: Compare ranked Solana token accounts and their shares of mint supply
  across finalized slots. Track changes in the opening cohort or analyze saved EVM
  holder snapshots.
metadata:
  id: skill:holder-position-analysis
  version: 2.6.4
  category: On-chain Analysis
---

# Holder and Position Analysis

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Measure changes in token-account balances, concentration and membership at two or more cutoffs. State the unit, denominator and coverage of each comparison.

**Trend wording.** In both the opening and the body, describe a reversal with its measured share as the subject. For example, “The share of total supply held by the top 10 addresses fell, then rose.” Use the same measure and direction when explaining what an endpoint comparison misses. Adapt the holder band, coverage, unit and directions to the observations, and express the finding in the reader’s language.

### Applicability and Scope

Use this Skill to check whether large Solana token accounts became more concentrated after launch. New reads support SPL Token and Token-2022 mints. New EVM holder pages and Solana population totals are paused. For historical comparisons using previously saved receipts, see the archive instructions below.

### Research Subject

Rank funded token accounts and retain the controlling owner of each account. Several accounts can share an owner. A ranked sample cannot establish the total holder population or identify beneficial owners.

### Input Parameters

For fresh data supply `"network":"solana"`, a verified `token` mint, `reference_slot` and `target_slot`. Use finalized slots at or before the requested UTC times and report the cutoffs used. For a trend, provide `intermediate_cutoffs` as a strictly increasing array of slots between the endpoints.

### Capability Limits

A rank exit can leave the address funded below rank 100. Purchases, sales, transfers, beneficial ownership and reasons for a balance change need transaction or attribution evidence. A complete snapshot can support rankings even if its dated supply is unavailable.

## 2. Data & Metrics

### Data Sources

For a Solana holder comparison, prepare these reads for each cutoff.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `solana.get_token_holders_at_slot` | Solana getTokenHoldersAtSlot | Funded token accounts ranked by balance. | Verified `mint` and finalized `slot`. | One row per token account in `holders` and one `snapshot` row. |
| `solana.get_account_info` | Solana getAccountInfo | Historical mint supply or a targeted token-account balance. | Mint or token-account public key and exact `config.slot`. | One requested account state in `accounts`, plus a `context` slot. |

Read each definition with `load_resource(id="data:<raw ID>")` and check the cost before submitting a new request. Call `query_data(method="rest", dataset_id="data:<raw ID>", params=<prepared params>, presentation="saved")`. Read up to 100 accounts per slot with `limit=100` and `sort_by="balance_desc"`. Use the mint account at the same slot for supply.

**Saved receipts.** Skip `--prepare` when comparing previously saved EVM pages. Supply the network, token contract, and either `reference_block` and `target_block` or `reference_date` and `target_date` in ISO format. Use intermediate cutoffs of the same type. Replay supports Ethereum, Base, BNB Smart Chain, Polygon PoS, Optimism and Gnosis. Use a saved Solana population count only when the mint, slot and observation time match the comparison. Leave missing totals unknown.

For a previously saved EVM snapshot, these optional reads can check an opening address at the later block when the address is absent from the page.

| ID | name | description | input | grain |
|---|---|---|---|---|
| `ethereum.eth_call` | Ethereum eth_call | ERC-20 balanceOf at the observed block. | Prepared transaction and block height. | One ABI-encoded balance per contract and address. |
| `base.eth_call` | Base eth_call | ERC-20 balanceOf at the observed block. | Prepared transaction and block height. | One ABI-encoded balance per contract and address. |
| `bsc.eth_call` | BNB Smart Chain eth_call | ERC-20 balanceOf at the observed block. | Prepared transaction and block height. | One ABI-encoded balance per contract and address. |

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Holder total and observation | Use `provider_holder_count` only when an archived receipt supplies a total. Check the recorded block or `holder_count_time`. | Leave the population unknown for fresh Solana reads. |
| Native | Account and balance | Use `funded_accounts_returned` and `observed_owner_count` to describe the ranked sample. For archived EVM pages, report `returned_row_count`. | Atomic units per account or address. One owner may control several accounts. |
| Native | Dated supply and precision | Use mint supply and decimals at the slot, or `total_supply` and `contract_decimals` on a saved EVM page. | Raw units with `token_decimals` for display. |
| Derived | Archived holder growth | Subtract the earlier total from the later total. Divide the difference by the earlier total and multiply by 100. Require comparable sources and increasing observation times. | Holders and percent. Leave growth unknown for a zero or missing baseline. |
| Derived | Concentration by rank | For k = 1, 10, 20, 50, 100, sum the largest positive balances available, then divide by dated supply and multiply by 100. Subtract reference from target for balance and share changes. | Atomic units, percent of supply and percentage points. `concentration.basis` identifies global rankings or the returned page. |
| Derived | Funded-balance concentration | For complete balances, compute Top 100 share of funded balances and HHI = 10,000 × sum of squared balance fractions. Subtract reference HHI from target HHI. | Percent and HHI points (up to 10,000). Both measures require a positive funded total. |
| Derived | Membership and positions | Compare the two verified top lists for entries, exits, retained positions and known balance changes. Retention = 100 × retained / reference list size. Compare full-population entries and exits only with complete owner sets. | Counts, percent and atomic units. On capped archived pages, compare appearances, disappearances and the aggregate balance change of addresses present on both pages. |

> **Note** On capped archived pages, each band's supply share is a lower bound for that cutoff's global top-k share. Its change measures the change between the two observed pages. A missing address has unknown balance. Supply percentages require a positive, consistent dated supply. The balances, holder totals and independently supported changes remain available.

### Reusable Calculation Script

| Script ID | Purpose |
|---|---|
| `script:holder-position-analysis/scripts/positions.py` | Prepare the Solana reads, then validate snapshots and compare ranked positions across cutoffs. |

> **Note** For fresh Solana data, run `run_python(script_path=<script ID>, args=["--prepare","--scope",<scope JSON>])`. After `query_data` with `presentation="saved"`, use `run_python(script_path=<script ID>, result_id=<first returned snapshot ID>, args=["--scope",<same scope JSON>,"--receipt-ids",<JSON array of remaining IDs>], presentation="saved")`. Alternatively repeat `--receipt <id>` for each additional receipt. Use `--summary` for counts and trends. Full output includes the addresses behind each change. With only some successful reads, pass all of them and report any actual source errors. With no successful read, report the source errors directly.

## 3. Analysis Methods

For a general review, start with the first two methods. Use the third and fourth to investigate the rank band that moved.

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Two-snapshot comparison | Did concentration change? | Rank each snapshot independently. Show opening, closing and net changes in Top 10, 20, 50 and 100 balances and shares of supply. | Subtract adjacent cumulative bands to isolate ranks 11–20, 21–50 and 51–100. A transfer or trade claim requires transaction evidence. |
| Multi-period trend | When did the change begin, persist or reverse? | Take at least three observations. Read `trend.points` in order and use `trend.runs` for the direction, start, end and number of consecutive intervals. Check balance and share separately. | Locate reversals between adjacent observations. When opening and closing values match, spell out what the endpoint comparison misses, for example “Looking only at the endpoints hides that the share of total supply held by the Top 10 addresses first fell and then rose.” Use the rank band and directions observed in the sample. A claim about concentration among beneficial owners requires evidence linking addresses to those owners. A missing value interrupts that metric's trend. A repeated archived timestamp cannot establish a second count observation. |
| Fixed opening list | What happened to the original large holders? | Match the same opening addresses at every cutoff. Read `fixed_cohort` for opening and observed ranks, listed status and balance change from opening. Count increases, decreases, unchanged and unknown balances. | An address may leave and reappear. Use its dated balance when available. Keep it in the cohort even when its position is unknown. |
| Balance contribution | Which addresses explain a ranked list's change? | Rebuild the list at both endpoints. Read `change.list_balance_change`. The change equals retained addresses' net balance change plus entrants' closing balances minus departures' opening balances. | Report the three signed terms and the largest address contributions. The amounts reconcile to the list's balance change. Inferring purchases or sales requires transaction evidence. |

For an unobserved balance, the full output includes a `balance_request` where an address lookup is supported (Solana, Ethereum, Base and BNB Smart Chain). If the question needs that balance, execute the prepared read and rerun with `--balance-receipt <id>` or `--balance-receipt-ids <JSON array>` for a batch. The dated balance can be verified even when the later rank is unknown.

The default tracked and attributed list is the Top 100. To investigate a particular band, set `focus_top` to 10, 20 or 50. This restricts the opening cohort and adds `change.focus_list_balance_change` for that band. All four concentration bands still use the same reads of up to 100 rows per cutoff.

Name the unit and coverage in each answer. Use the token account as the rank unit on Solana. On a saved capped EVM page, describe changes only for returned addresses. A missing total or supply leaves that metric unknown.

## 4. Result Delivery

**Result.** Lead with the answer and the cutoffs. For an overview, compare opening and closing balances and shares for the four rank bands. Identify the largest change and report its direction. For questions about drivers, give the three signed balance contributions in the same units and identify the largest positions. For a trend, name the measured share and the interval of any reversal. Only describe holder growth when matched archived evidence supports it.

**Rationale.** Cite per-cutoff source IDs and observation times, actual address coverage, supply reconciliation and source limitations. The Research result preserves `analysis_scope`, `reference`, `target`, `change`, `fixed_cohort`, `findings` and `evidence`, with `trend` for three or more cutoffs. When a cutoff or denominator is missing, show the established measurements and identify the unresolved comparison.

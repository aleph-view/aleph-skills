# Aleph Skills and Research

Use a Skill for a focused question, such as whether more trading reflects higher dollar volume or a smaller market cap. Use Research for a question that spans several Skills, such as checking why a token selected on a discovery board moved.

## Install

Preview the catalog before installing anything. The default search covers the skills directory. Use the full search to include both Research workflows.

~~~sh
npx skills add aleph-view/aleph-skills --list
npx skills add aleph-view/aleph-skills --full-depth --list
npx skills add aleph-view/aleph-skills --skill meme-token-anomaly-detection -a codex
~~~

To install a Research workflow, add the linked Skills you need as well. To use the whole collection in a fresh project, run the following command.

~~~sh
npx skills add aleph-view/aleph-skills --full-depth --skill '*' -a codex
~~~

You can also clone the project and copy a package directory, including its scripts and references, to your agent's skills folder. Each package starts with SKILL.md. A script ID such as script:meme-token-anomaly-detection/scripts/screen_board.py points to a file inside that package.

## Connect to Aleph

Use the personal key from your [Aleph account](https://alephview.com/account/). Keep the key in your client's secret store. Avoid putting it in a prompt, project file or shell history.

- **MCP**. Add a Streamable HTTP server at https://alephview.com/mcp and supply your key through the Authorization header using the Bearer scheme. List the tools, search in English with search_skills or search_research_tasks, then call load_resource on the chosen ID. Load the current data definition before a query. For Research, pass the returned research_run to every query in that run.
- **CLI**. Install the [Aleph CLI](https://github.com/aleph-view/aleph-cli) or download the [executable](https://alephview.com/api/cli/aleph) and make it executable. Use Python 3.12 for the bundled analysis scripts. Set ALEPH_API_KEY through your local secret manager. Set ALEPH_SKILLS_DIR to the folder containing the installed package directories if your agent uses a custom location.

~~~sh
aleph skill search "meme token"
aleph skill show meme-token-anomaly-detection
aleph skill run meme-token-anomaly-detection screen_board.py --help
~~~

## Data and charges

Installation includes instructions and local analysis code. Market observations come from Aleph at query time. Check the selected data contract, access requirements, coverage, price and account balance first. A page, fallback or variable-cost read can incur additional charges. Historical SQL and retired X feeds are unavailable. Preserve unknown values and report partial coverage.

Use a new request UUID for a new paid read. If delivery is uncertain, repeat the same arguments and UUID. Save each result ID and reuse the matching snapshot for follow-up analysis. A saved result belongs to the account that created it. Never commit credentials, receipts or customer data.

## Catalog and updates

Each package carries a version in its front matter. Review the [change history](https://github.com/aleph-view/aleph-skills/commits/main/) and record the commit used for a reproducible installation. Use `npx skills check` to check for updates. For a fixed revision, clone this repository, check out the chosen commit and pass the local directory to `npx skills add`. Keep your own modifications separate.

| Type | Category | Package | Version |
|---|---|---|---|
| Research | Market | [token-analysis](research/market/token-analysis/SKILL.md) | 1.0.2 |
| Research | Market | [token-discovery](research/market/token-discovery/SKILL.md) | 1.0.2 |
| Skills | DeFi Protocols | [chain-capital-flow-analysis](skills/defi-protocols/chain-capital-flow-analysis/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [chain-ecosystem-analysis](skills/defi-protocols/chain-ecosystem-analysis/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [chain-ecosystem-discovery](skills/defi-protocols/chain-ecosystem-discovery/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [defi-lending-risk](skills/defi-protocols/defi-lending-risk/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [defi-protocol-economics](skills/defi-protocols/defi-protocol-economics/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [defi-protocol-growth](skills/defi-protocols/defi-protocol-growth/SKILL.md) | 1.1.0 |
| Skills | DeFi Protocols | [defi-yield-and-exit](skills/defi-protocols/defi-yield-and-exit/SKILL.md) | 1.1.0 |
| Skills | Institutional Capital | [corporate-crypto-treasury-analysis](skills/institutional-capital/corporate-crypto-treasury-analysis/SKILL.md) | 1.0.1 |
| Skills | Institutional Capital | [venture-funding-and-investor-activity](skills/institutional-capital/venture-funding-and-investor-activity/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [asset-identity-and-valuation](skills/market-analysis/asset-identity-and-valuation/SKILL.md) | 1.2.2 |
| Skills | Market Analysis | [catalyst-calendar-and-status-tracking](skills/market-analysis/catalyst-calendar-and-status-tracking/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [centralized-perpetual-market-discovery](skills/market-analysis/centralized-perpetual-market-discovery/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [cross-venue-funding-comparison](skills/market-analysis/cross-venue-funding-comparison/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [crypto-market-overview](skills/market-analysis/crypto-market-overview/SKILL.md) | 2.1.0 |
| Skills | Market Analysis | [crypto-news-discovery](skills/market-analysis/crypto-news-discovery/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [funding-basis-and-open-interest](skills/market-analysis/funding-basis-and-open-interest/SKILL.md) | 1.1.1 |
| Skills | Market Analysis | [market-breadth-and-rotation](skills/market-analysis/market-breadth-and-rotation/SKILL.md) | 2.1.2 |
| Skills | Market Analysis | [market-capital-flows](skills/market-analysis/market-capital-flows/SKILL.md) | 2.1.0 |
| Skills | Market Analysis | [market-leverage-and-risk](skills/market-analysis/market-leverage-and-risk/SKILL.md) | 2.2.0 |
| Skills | Market Analysis | [news-and-event-impact](skills/market-analysis/news-and-event-impact/SKILL.md) | 1.1.2 |
| Skills | Market Analysis | [onchain-liquidation-review](skills/market-analysis/onchain-liquidation-review/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [onchain-perpetual-market-discovery](skills/market-analysis/onchain-perpetual-market-discovery/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [onchain-perpetual-market-structure](skills/market-analysis/onchain-perpetual-market-structure/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [perpetual-trader-profile](skills/market-analysis/perpetual-trader-profile/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [perpetual-whale-activity-discovery](skills/market-analysis/perpetual-whale-activity-discovery/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [relative-returns-and-drawdowns](skills/market-analysis/relative-returns-and-drawdowns/SKILL.md) | 1.2.1 |
| Skills | Market Analysis | [rwa-market-asset-analysis](skills/market-analysis/rwa-market-asset-analysis/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [single-asset-research](skills/market-analysis/single-asset-research/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [spot-liquidity-and-spreads](skills/market-analysis/spot-liquidity-and-spreads/SKILL.md) | 1.1.2 |
| Skills | Market Analysis | [stablecoin-market-risk-analysis](skills/market-analysis/stablecoin-market-risk-analysis/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [token-supply-and-emission-analysis](skills/market-analysis/token-supply-and-emission-analysis/SKILL.md) | 1.0.0 |
| Skills | Market Analysis | [token-unlock-and-allocation-analysis](skills/market-analysis/token-unlock-and-allocation-analysis/SKILL.md) | 1.1.0 |
| Skills | Market Analysis | [trading-volume-and-turnover](skills/market-analysis/trading-volume-and-turnover/SKILL.md) | 1.2.1 |
| Skills | On-chain Analysis | [buy-sell-pressure-analysis](skills/on-chain-analysis/buy-sell-pressure-analysis/SKILL.md) | 2.7.2 |
| Skills | On-chain Analysis | [execution-cost-analysis](skills/on-chain-analysis/execution-cost-analysis/SKILL.md) | 1.4.1 |
| Skills | On-chain Analysis | [holder-position-analysis](skills/on-chain-analysis/holder-position-analysis/SKILL.md) | 2.6.4 |
| Skills | On-chain Analysis | [onchain-token-deep-analysis](skills/on-chain-analysis/onchain-token-deep-analysis/SKILL.md) | 1.2.3 |
| Skills | On-chain Analysis | [pool-liquidity-analysis](skills/on-chain-analysis/pool-liquidity-analysis/SKILL.md) | 1.4.3 |
| Skills | On-chain Analysis | [price-performance-analysis](skills/on-chain-analysis/price-performance-analysis/SKILL.md) | 3.3.1 |
| Skills | On-chain Analysis | [smart-money-tracking](skills/on-chain-analysis/smart-money-tracking/SKILL.md) | 0.5.0 |
| Skills | On-chain Analysis | [token-basic-information-analysis](skills/on-chain-analysis/token-basic-information-analysis/SKILL.md) | 3.0.1 |
| Skills | On-chain Analysis | [token-narrative-analysis](skills/on-chain-analysis/token-narrative-analysis/SKILL.md) | 1.0.2 |
| Skills | On-chain Analysis | [token-security-review](skills/on-chain-analysis/token-security-review/SKILL.md) | 3.0.2 |
| Skills | Token Discovery | [airdrop-discovery-and-analysis](skills/token-discovery/airdrop-discovery-and-analysis/SKILL.md) | 1.1.0 |
| Skills | Token Discovery | [market-sector-discovery](skills/token-discovery/market-sector-discovery/SKILL.md) | 1.5.0 |
| Skills | Token Discovery | [meme-token-anomaly-detection](skills/token-discovery/meme-token-anomaly-detection/SKILL.md) | 1.0.4 |
| Skills | Token Discovery | [new-token-launch-screening](skills/token-discovery/new-token-launch-screening/SKILL.md) | 1.2.3 |
| Skills | Token Discovery | [trending-asset-screening](skills/token-discovery/trending-asset-screening/SKILL.md) | 2.1.4 |
| Skills | Token Discovery | [trending-token-screening](skills/token-discovery/trending-token-screening/SKILL.md) | 1.1.1 |
| Skills | Wallet Analytics | [portfolio-activity-analysis](skills/wallet-analytics/portfolio-activity-analysis/SKILL.md) | 1.2.1 |
| Skills | Wallet Analytics | [portfolio-asset-analysis](skills/wallet-analytics/portfolio-asset-analysis/SKILL.md) | 1.2.1 |
| Skills | Wallet Analytics | [portfolio-performance-attribution](skills/wallet-analytics/portfolio-performance-attribution/SKILL.md) | 1.2.1 |
| Skills | Wallet Analytics | [portfolio-risk-analysis](skills/wallet-analytics/portfolio-risk-analysis/SKILL.md) | 1.2.1 |
| Skills | Wallet Analytics | [smart-money-wallet-discovery](skills/wallet-analytics/smart-money-wallet-discovery/SKILL.md) | 2.1.0 |

Original author and license notices remain with their respective works. Access to a data source depends on its terms and your Aleph plan.

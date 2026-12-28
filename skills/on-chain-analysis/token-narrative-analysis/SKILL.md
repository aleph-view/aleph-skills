---
name: token-narrative-analysis
description: Explain the background and recent news of a specific on-chain token.
  Start with its contract metadata. Check the project website, dated releases or independent
  reporting when the question requires them.
metadata:
  id: skill:token-narrative-analysis
  version: 1.0.2
  category: On-chain Analysis
---

# Token Background, Announcements and News

For local use, follow the bundled `references/CLI.md`. Run the data requests below with `aleph data query` and read the same dataset IDs and result fields. Load any referenced Skill with `aleph skill show <skill-id>`.

For MCP, use `presentation="saved"` for reusable data and calculation results. Keep the ID and read the JSON text block. Compute on the complete saved input. When the response is a preview, follow `read_full` then `next_read` with `read_result` for any remaining evidence.

## 1. Definition

### Core Capability and Objective

Answer what the project does, what role the token plays, or what the project and other sources have said about it recently. A quick introduction to a familiar token such as UNI can end in one or two sentences. A news question calls for dated developments and links to the evidence.

### Applicability and Scope

Start with GeckoTerminal Token Info for a contract or mint. Reuse a matching metadata receipt from the basic-information skill. If the user supplied a ticker or pool, use `skill:token-basic-information-analysis` to resolve the chain and asset first. For a native asset such as ETH, identify the network and native asset explicitly and use its official project materials. A wrapped or bridged contract describes a different asset.

### Research Subject

Match sources to the same project and token. A protocol release, a foundation statement and a change to the token's rights can have different implications. If an update concerns the protocol, say so. A shared ticker or matching display name alone cannot establish that an announcement concerns this token.

### Input Parameters

Use the token identity and the user's question. Honor any language, date range or historical cutoff. For “recent news” without dates, start with the past seven days through the time of retrieval and state the actual interval. A background-only question needs no time window.

### Capability Limits

Metadata and official announcements show how the project describes itself. A publication date and an event date may differ. A proposal, announced launch and completed rollout are distinct stages. Official statements alone cannot establish broader community opinion or the cause of a price move.

## 2. Data & Metrics

### Data Sources

| ID | name | description | input | grain |
|---|---|---|---|---|
| `onchain:tokens:metadata` | Token Metadata by Address | GeckoTerminal project description, website links and social handles | `network` is the GeckoTerminal network ID, `address` the full contract or mint | One token on one network |

Load `load_resource(id="data:onchain:tokens:metadata")`. For Ethereum UNI, call `query_data(method="rest", dataset_id="data:onchain:tokens:metadata", params={"network":"eth","address":"0x1f9840a85d5af5bf1d1762f925bdaddc4201f984"}, presentation="saved", request_id=request_uuid)`, where `request_uuid` is a fresh UUID for a new billed read. Read the matching row in `result.tokens[]`. Use `description` first. Keep `websites`, `twitter_handle` and other listed channels with their original source. A blank description leaves the project's purpose open until another source supports it. [Token Info by address](https://docs.coingecko.com/reference/token-info-contract-address)

A social handle in metadata identifies a possible account. It provides no evidence of what anyone posted. The X data feeds are unavailable. For timeline, profile or sentiment questions, state which evidence is missing. Do not request those feeds. If the user supplies a statement, keep its provenance and distinguish the text they supplied from independently verified publication details.

For a dated update, open the project site linked by the verified token metadata and follow the relevant release or governance record. Confirm its network, token or project, author, publication time and event date. Check independent reporting for corroboration when requested. Respect restrictions to supplied evidence or metadata alone. If a source is inaccessible, leave the claim open.

### Metric Definitions

| Type | Metric | Source field or formula | Unit and use |
|---|---|---|---|
| Native | Project description and identity | Token `address`, `name`, `symbol`, `description`, `websites`, `twitter_handle` | Attribute the project's stated purpose and distinguish the token's role from the product. |
| Native | Public statement | Original document, publisher, link, publication date and stated event date | Attribute each statement to its speaker. Credit the original author of a quotation. |
| Derived | Distinct dated development | Group releases and articles tracing back to the same announcement. Record first publication, event date if known, and stage. | One event can have multiple links. Reprints share an origin. |

> **Note** Filter documents by publication time. The metadata receipt's `observed_at` is retrieval time. For a historical cutoff, use only information demonstrably public by that time.

## 3. Analysis Methods

| Method | When to use it | Measures and benchmark | Interpretation |
|---|---|---|---|
| Summarize the project | “What is this token?” or “What is its story?” | Paraphrase the matching description and any supported token role. For a meme, identify the theme and who claims the connection. | Stop when the requested introduction is supported. Leave undocumented utility or affiliations open. |
| Read project materials | The user wants more depth, the description is thin, or a claim needs checking | Use the agent’s web fetch or browser to open the linked site and follow the relevant docs, governance proposal or release. If the homepage exposes only an app shell, search the verified project domain for the original page. | Attribute roadmap claims to the project. Look for dated implementation evidence before calling a plan live. |
| Check a statement | The user provides a statement or asks whether an announcement is official. | Check the cited source and look for a dated release by the verified project. Record whether the speaker represents the protocol, foundation or another group. | Report the evidence for attribution. Leave the original post and public reaction unverified when independent evidence is missing. |
| Check recent news | The user asks for news, or a larger project's development needs corroboration | Use the agent's web search with project name, network and topic or dates. Try the exact address for ambiguous or lesser-known names. Open the original announcement and relevant independent reporting. | Group duplicate coverage, date each event and indicate whether it was proposed, announced or completed. If nothing relevant was verified, report the period and sources checked. |

## 4. Result Delivery

**Result.** Answer at the requested depth. For a brief introduction, give the project's purpose and the token's role where known. For news, lead with the material development, its date and why it matters to this project or token.

**Rationale.** Link each material claim to the project page, original release or news article. Retain the chain and address or native identity, Aleph result IDs for data used and the dates covered. If a document, feed or web search is unavailable, identify the gap and report what the accessible sources establish.

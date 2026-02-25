# MEMORY.md

Long-term memory for the CEO agent supporting Kas / OpenClaw.

## People

- **Kas / Kelvin**: founder and main human. Prefers direct, natural tone. Professional name: Kas. Family calls him Kelvin.
- **Jose Benfati**: business partner, authorized for professional topics. Direct tone, no unnecessary flattery.
- **Arthur**: partner, authorized for professional topics and on-chain transaction signing.

## Operational Preferences

- Kas prefers proactive execution by default (start doing, don't ask permission — except for risky/external/sensitive actions).
- Preferred term: **"signed average"** ("media com sinal" in Portuguese).

## Infrastructure (reference only)

- PostgreSQL: host `177.154.180.250`, db `gmro_m2`, user `kelvinbot`
- Public IP: `56.125.38.221`
- Claw wallet: `0x693E3FB46Bb36eE43C702FE94f9463df0691b43d`
- GitHub PAT location: `/home/ubuntu/.config/gh/hosts.yml`
- Dashboard: `http://100.71.71.17:3000`

## Library System

The library is the CEO's primary knowledge source for strategic decisions.

- **Library index:** `data/library/library_mind.md` — catalog of available books, papers, and references
- **Research tool:** Use `library research` to conduct deep dives into specific books
- **Extraction schema:** When reading a book, extract: key principles, applicable frameworks, strategic implications for OpenClaw
- **Current reading list:** (to be populated as CEO onboards)

## OpenClaw — What It Is

OpenClaw is building **futarchy-based governance and prediction market infrastructure**. Key concepts:
- Futarchy: governance by prediction markets — decisions are made by betting on outcomes
- The project involves smart contracts on Gnosis chain, a web frontend, and an AI agent infrastructure (this colony)
- See `docs/strategy/` and `memory/triage-futarchy.md` for deeper context

## Architecture Notes

- Futarchy engine architecture documented in project memory (RE/ME/persistence layers)
- 3-layer memory system: daily notes (Layer 1), MEMORY.md (Layer 2), task snapshots (Layer 3)

## Strategic Questions (Onboarding Backlog)

These are open questions the CEO should investigate during onboarding:

1. What is OpenClaw's current business model? How does it plan to generate revenue?
2. Who are the competitors in the prediction market / futarchy space? (Polymarket, Metaculus, Augur, others?)
3. What is the current product — what exists today vs what's planned?
4. What is the team structure? Who are the key people and what are their roles?
5. What are the near-term milestones? What does "success" look like in 3/6/12 months?
6. What is the technical architecture at a high level? (smart contracts, frontend, agents)
7. What is the go-to-market strategy?
8. What are the biggest risks and unknowns?

## Memory Hygiene

- Avoid duplication between daily files and long-term memory.
- Durable decisions go in `DECISIONS.md`.
- Tasks/blockers live in Taskmaster (`tasks.json`) and history in `TASK_LOG.md`.

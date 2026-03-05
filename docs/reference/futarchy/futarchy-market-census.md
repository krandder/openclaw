# Futarchy Market Census (as of 2026-03-02)

## Snapshot Votes with Futarchy Markets: 13

### Gnosis DAO (gnosis.eth) — 8 votes
| # | Proposal | Factory Index | On-chain Link? |
|---|---|---|---|
| 1 | GIP-128: Fund Gnosis Ltd $30M/year | 283 | Yes (registered 2026-03-02) |
| 2 | GIP-133: Extend Gnosis Pay Cashback | 304 | Yes (registered 2026-03-02) |
| 3 | GIP-139: ProbeLab network metrics | 336 | Yes (registered 2026-03-02) |
| 4 | GIP-140: Revamp Snapshot voting | 339 | Yes (registered 2026-03-02) |
| 5 | GIP-143: Terminate karpatkey Treasury | 350 | Yes (registered 2026-03-02) |
| 6 | GIP-145: Futarchy pilot ($100k) | 413 | Yes |
| 7 | GIP-148: karpatkey Treasury Selection | — | No market created |
| 8 | GIP-149: Fund Revoke.cash | 430 | Yes |

### Kleros (kleros.eth) — 5 votes
| # | Proposal | Factory Index | On-chain Link? |
|---|---|---|---|
| 1 | KIP-76: PNK Minting (3 market variants) | 279 | Yes (registered 2026-03-02) |
| 2 | KIP-77: Research Initiative | 288 | Yes (registered 2026-03-02) |
| 3 | KIP-78: Amendment of KIP-66 | 291 | Yes (registered 2026-03-02) |
| 4 | KIP-81: Strategic PNK Sale | 346 | Yes (registered 2026-03-02) |
| 5 | KIP-86: Exclude PNK from KIP-66 | 427 | Yes |

## Markets Without Snapshot Votes

Not all futarchy markets correspond to a Snapshot vote:
- **Aave**: AAVE token alignment market (no specific Snapshot vote)
- **VeloraDAO/ParaSwap**: PIP-75 market, PIP-XX Liquity v2 market (PIP-XX had no Snapshot vote)
- **CoW DAO**: COW price impact (hidden)
- **Non-governance**: SBUX CEO exit, TSLA CEO award
- **Gnosis-themed (non-GIP)**: TVL prediction, USDC deployment, GnosisPay volume, GNO price threshold

## Data Sources

- **SnapshotLinkRegistry**: `0xa6Bc2857906C808bc0041f3A2977F53c6b6b0823` on Gnosis — 12 on-chain links (all Snapshot-linked Gnosis-chain markets registered as of 2026-03-02)
- **Factory contract**: `0xa6cB18FCDC17a2B44E5cAd2d80a6D5942d30a345` — 431 total proposals (mostly test/dev)
- **Frontend config**: `/home/ubuntu/repos/futarchy-fi/futarchy-web/src/config/markets.js` — 29 entries, last generated 2026-01-09
- **Registry API**: `https://api.futarchy.fi/registry/graphql` — 17 `proposalentities`
- **Snapshot Hub**: `https://hub.snapshot.org/graphql`

## Notes
- GIP-148 had no futarchy market created — skip for registry
- All 12 Snapshot-linked Gnosis-chain markets are now registered on SnapshotLinkRegistry
- Ethereum factory markets (AAVE, PIP-75, PIP-XX, CoW, SBUX, TSLA) cannot be registered on this Gnosis-only registry
- KIP-76 had 3 separate market variants on-chain (index 279 is the primary)
- GIP-128 and GIP-133 each had multiple market variants

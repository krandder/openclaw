# T145 — ERC-8004 and Relevance to FAO Arbitration

**Date:** 2026-02-23
**Author:** analyst
**Status:** Research complete

---

## 1. ERC-8004 Summary

ERC-8004 ("Trustless Agents") is an Ethereum standard that went live on mainnet on 2026-01-29. It provides three on-chain registries for autonomous agent discovery, reputation, and validation:

| Registry | Purpose | Key Primitive |
|----------|---------|---------------|
| **IdentityRegistry** | Agent discovery. ERC-721-based token where tokenURI resolves to an agent registration file (JSON with name, description, services, endpoints). | `register(agentURI, metadata[]) → agentId` |
| **ReputationRegistry** | Feedback signals. Clients post signed scores (int128) with optional tags and URIs. Supports revocation and response. | `giveFeedback(agentId, value, tags, uri)` |
| **ValidationRegistry** | Independent verification. Agent owners request validation from specific validators; validators respond with 0-100 scores. | `validationRequest(validator, agentId, requestURI)` |

**Authors:** Marco De Rossi (MetaMask), Davide Crapis (Ethereum Foundation), Jordan Ellis (Google), Erik Reppel (Coinbase).

**Key design choices:**
- Identity is an ERC-721 token — composable with wallets, marketplaces, NFT tooling
- Agent wallet binding requires EIP-712 signature (EOAs) or ERC-1271 (smart contracts)
- Reputation is raw signal storage, not an algorithm — scoring logic stays off-chain
- Validation is request/response with progressive states (validators can update responses)
- All heavy data stays off-chain via URIs; on-chain stores hashes for integrity

---

## 2. FAO Arbitration Architecture (recap)

From the T100-T116 implementation cycle:

| Component | Role |
|-----------|------|
| **FutarchyArbitration.sol** | Core contract. Manages proposals with bonding (YES/NO), graduation queue, evaluation cycle, settlement, withdrawals. Owner-controlled via `setEvaluator`. |
| **IFutarchyArbitrationEvaluator** | Interface for evaluation strategy. Called by arbitration contract to resolve active proposals. |
| **FutarchyEvaluator.sol** | CTF-based evaluator. Reads Gnosis Conditional Token Framework payouts to determine proposal outcomes. Owner-bound proposalId→futarchyProposal mapping. |
| **ManualEvaluator.sol** | Simple Ownable evaluator for testing. Owner directly calls `resolveActiveEvaluation(bool)`. |
| **SXArbitrationExecutionStrategy.sol** | Snapshot X integration. Gates `Space.execute()` behind `FutarchyArbitration.isAccepted(arbId)`. |

**Key actors in the system:**
- **Proposal creators** — submit proposals to the queue
- **Bonders** — stake YES/NO bonds on proposals
- **Evaluator owner** — maps proposalIds to futarchy proposal addresses
- **Arbitration owner** — sets the evaluator contract (intended: timelock in prod)

---

## 3. Integration Ideas (viable)

### 3.1 Evaluator Identity and Discovery

**Idea:** Register each FutarchyEvaluator instance as an ERC-8004 agent.

**How:** When deploying a new evaluator (FutarchyEvaluator, ManualEvaluator, or future types), register it in the IdentityRegistry with an `agentURI` pointing to a JSON file describing:
- Evaluator type (CTF-based, manual, oracle-based, etc.)
- Supported chains and contract addresses
- Resolution methodology (how it determines YES/NO outcomes)
- Associated FutarchyArbitration contract address

**Value:** Enables standardized discovery of evaluators. A governance UI could list all registered evaluators and let arbitration owners pick one. Third-party evaluators could register and compete on reputation.

**Effort:** Low. Registration is a single `register()` call per evaluator deployment. No changes to arbitration core contracts.

**Verdict: Worth doing.** Low effort, enables ecosystem growth.

### 3.2 Evaluator Reputation via Feedback

**Idea:** After each proposal resolution, automatically post feedback to the ReputationRegistry for the evaluator agent.

**How:** Add a post-resolution hook (or off-chain indexer) that calls `giveFeedback(evaluatorAgentId, score, tag1="resolution", tag2=proposalId)` after `resolveActiveEvaluation()` succeeds. Score could reflect:
- Resolution speed (time from evaluation start to resolution)
- Whether the CTF outcome was later disputed
- Whether the resolution matched community expectations

**Value:** Builds a verifiable track record for each evaluator. Governance can set minimum reputation thresholds before allowing an evaluator to be bound to high-stakes arbitration contracts.

**Effort:** Medium. Requires either a post-resolution callback in the arbitration contract or an off-chain indexer watching `EvaluationResolved` events.

**Verdict: Worth exploring after launch.** Adds accountability but not critical for v1.

### 3.3 Validator-Gated Evaluator Binding

**Idea:** Before `setEvaluator()` is called on a FutarchyArbitration contract, require that the evaluator has passed validation in the ValidationRegistry.

**How:** Modify `setEvaluator()` (or add a governance wrapper) to check:
```solidity
(, , uint8 response, , , ) = validationRegistry.getValidationStatus(requestHash);
require(response >= 50, "evaluator not validated");
```

**Value:** Adds an independent audit gate before an evaluator can influence proposal outcomes. Prevents deploying untested or malicious evaluators.

**Effort:** Medium. Requires modifying the evaluator binding flow (either in contract or in a governance wrapper). Needs to define who the validators are and what they check.

**Verdict: Worth doing for production.** Important security layer for high-stakes deployments.

### 3.4 Proposal Creator Identity

**Idea:** Require proposal creators to have an ERC-8004 identity before submitting to the graduation queue.

**How:** In `createProposal()` or `createProposalWithId()`, check that `msg.sender` or the proposal's designated author owns an IdentityRegistry token.

**Value:** Sybil resistance for proposal spam. Combined with reputation, could gate proposal creation behind minimum reputation thresholds.

**Effort:** Low (one `balanceOf` check). But adds friction and external dependency.

**Verdict: Consider for v2.** Useful anti-spam mechanism but adds onboarding friction. Not needed for initial controlled deployment where proposal creators are known.

---

## 4. Non-Ideas (evaluated and rejected)

### 4.1 Bonder Identity Requirements

**Rejected.** Requiring ERC-8004 identity for YES/NO bonders would add unnecessary friction to what should be a permissionless economic mechanism. Bonding is already self-regulating via capital requirements (you put money at risk). Adding identity gates would reduce participation and liquidity without meaningful security gain.

### 4.2 On-Chain Reputation-Based Bond Thresholds

**Rejected.** Adjusting `requiredYes(queueLen)` based on the proposer's reputation score sounds elegant but introduces oracle risk (reputation data could be manipulated), adds gas costs, and complicates the currently clean exponential doubling formula (`baseX * 2^queueLen`). The bonding mechanism already prices in conviction — reputation shouldn't modify it.

### 4.3 Using IdentityRegistry as the Arbitration Proposal Registry

**Rejected.** FutarchyArbitration already has its own proposal ID space and state machine (OPEN→QUEUED→EVALUATING→SETTLED). Mapping proposals to ERC-721 identity tokens would create a confusing dual-identity system with no clear benefit. Proposals are ephemeral (they resolve); agents are persistent.

### 4.4 Replacing Ownable2Step with Identity-Based Ownership

**Rejected.** T197 proposes replacing the DEPLOYER pattern with Ownable2Step for `setEvaluator`. Using ERC-8004 identity-based ownership instead would add an unnecessary indirection layer. OpenZeppelin's Ownable2Step is battle-tested, well-understood, and doesn't require an external registry dependency. The owner can still have an ERC-8004 identity separately.

### 4.5 Storing Proposal Outcomes in ReputationRegistry

**Rejected.** Proposal outcomes (YES won, NO won) are settlement facts, not reputation signals. They belong in the arbitration contract's state (where they already are via `ProposalState.SETTLED`). The ReputationRegistry is for subjective feedback about agent performance, not objective on-chain facts.

---

## 5. Security Implications

### 5.1 New attack surfaces if ERC-8004 is integrated

| Surface | Risk | Mitigation |
|---------|------|-----------|
| **Identity token transfer** | If an evaluator's identity NFT is transferred, the `agentWallet` is auto-cleared. Could cause discovery failures if governance UIs rely on wallet lookups. | Document that evaluator identity tokens should be non-transferable (use soulbound pattern or lock in contract). |
| **Reputation manipulation** | Sybil accounts could spam positive feedback to inflate an evaluator's reputation, then deploy a malicious evaluator. | Use `clientAddresses` filtering in `getSummary()` to whitelist trusted feedback sources. Don't rely on raw count alone. |
| **Validator collusion** | If validators in the ValidationRegistry collude with a malicious evaluator operator, the validation gate (3.3) provides false assurance. | Use multiple independent validators with threshold agreement. Combine with timelock on `setEvaluator()`. |
| **Registry availability** | If IdentityRegistry or ReputationRegistry contracts are paused or unavailable, gating logic could lock up the arbitration system. | All ERC-8004 checks should be advisory (soft gates) not blocking (hard gates) in v1. Graduate to hard gates once the registries prove reliable. |
| **Gas costs** | On-chain reputation lookups in hot paths (proposal creation, bonding) add gas. | Keep ERC-8004 lookups in governance/admin paths only, never in the bonding or settlement hot path. |

### 5.2 Gnosis Chain deployment consideration

ERC-8004 is deployed on Ethereum mainnet. FAO arbitration is on Gnosis Chain. Cross-chain registry lookups would require a bridge or a Gnosis deployment of the registries.

**Recommendation:** If ERC-8004 integration is pursued, deploy the registries on Gnosis Chain directly (the contracts are open source and chain-agnostic). Alternatively, use an off-chain indexer that reads from Ethereum mainnet and provides Gnosis-local attestations.

---

## 6. Recommendation

### For v1 (current launch)

**Do nothing.** The arbitration system is self-contained and doesn't need ERC-8004 for its core security model. Focus on getting T99/T101 unblocked, CI green (T172), and the launch gate (T472) passed.

### For v2 (post-launch, ecosystem growth)

Implement in this order:
1. **Evaluator Identity (3.1)** — register evaluators in IdentityRegistry at deploy time (low effort, high discoverability value)
2. **Validator-Gated Evaluator Binding (3.3)** — add audit gate before `setEvaluator()` (medium effort, high security value)
3. **Evaluator Reputation (3.2)** — build reputation trail via post-resolution feedback (medium effort, grows over time)
4. **Proposal Creator Identity (3.4)** — anti-spam for open deployments (low effort, v2+ only)

### Total integration effort estimate

- v2 Phase 1 (identity + validation gate): ~1-2 weeks coder time
- v2 Phase 2 (reputation + creator identity): ~1-2 weeks coder time
- Prerequisite: ERC-8004 registries deployed on Gnosis Chain (or bridge solution)

---

## Sources

- [ERC-8004 Official Specification](https://eips.ethereum.org/EIPS/eip-8004)
- [ERC-8004 Discussion — Fellowship of Ethereum Magicians](https://ethereum-magicians.org/t/erc-8004-trustless-agents/25098)
- [ERC-8004 Practical Explainer — Composable Security](https://composable-security.com/blog/erc-8004-a-practical-explainer-for-trustless-agents/)
- [awesome-erc8004 Resource List](https://github.com/sudeepb02/awesome-erc8004)
- FAO arbitration architecture from TASK_LOG T100-T116 implementation cycle

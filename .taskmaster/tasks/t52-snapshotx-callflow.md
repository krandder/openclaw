# T52 — Snapshot X execution strategy call flow + ProposalStatus enum values

Pinned repo/version:
- https://github.com/snapshot-labs/sx-evm
- commit: `c768f7a7c93ed79c1e63163762ddff40e9180f5f`
- checked out at: `repos/futarchy-fi/FAO/lib/sx-evm`

## ProposalStatus enum (ordering + meaning)
Source: `lib/sx-evm/src/types.sol`

```solidity
enum ProposalStatus {
    VotingDelay,
    VotingPeriod,
    VotingPeriodAccepted,
    Accepted,
    Executed,
    Rejected,
    Cancelled
}
```

Notes:
- `FinalizationStatus` (stored in the Proposal) is separate and has values: `Pending | Executed | Cancelled`.
- Most strategies map `(FinalizationStatus, block.number windows, vote tallies)` → `ProposalStatus`.

## Call flow (status + execute)
### Status
- `Space.getProposalStatus(proposalId)` loads the proposal and **delegates** to the proposal’s `executionStrategy.getProposalStatus(...)`.
- It passes current tallies from `Space.votePower[proposalId][Choice.*]`.

Source:
- `lib/sx-evm/src/Space.sol#getProposalStatus`

### Execute
- `Space.execute(proposalId, executionPayload)` is the entry point.
- It verifies:
  - proposal exists
  - `keccak256(executionPayload)` matches stored `proposal.executionPayloadHash`
  - proposal is not already finalized (`finalizationStatus == Pending`)
- It then sets `proposal.finalizationStatus = Executed` **before** calling the strategy (reentrancy mitigation), and calls:

```solidity
proposal.executionStrategy.execute(
  proposalId,
  cachedProposal,
  votesFor,
  votesAgainst,
  votesAbstain,
  executionPayload
);
```

Source:
- `lib/sx-evm/src/Space.sol#execute`
- `lib/sx-evm/src/interfaces/IExecutionStrategy.sol`

## Reference: SimpleQuorumExecutionStrategy status logic
Source: `lib/sx-evm/src/execution-strategies/SimpleQuorumExecutionStrategy.sol#getProposalStatus`

Decision outline:
1) If `finalizationStatus==Cancelled` → `Cancelled`
2) Else if `finalizationStatus==Executed` → `Executed`
3) Else if `block < startBlockNumber` → `VotingDelay`
4) Else if `block < minEndBlockNumber` → `VotingPeriod`
5) Else if `block < maxEndBlockNumber`:
   - if accepted → `VotingPeriodAccepted`
   - else → `VotingPeriod`
6) Else if accepted → `Accepted`
7) Else → `Rejected`

Where `accepted := quorumReached(quorum, votesFor, votesAbstain) && (votesFor > votesAgainst)`.

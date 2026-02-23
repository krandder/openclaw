# T51 — Snapshot X Solidity sources (upstream)

## Conclusion
The upstream Snapshot X Solidity (EVM) contracts live in **snapshot-labs/sx-evm**.

- Repo: https://github.com/snapshot-labs/sx-evm
- Commit pinned for reference: `c768f7a7c93ed79c1e63163762ddff40e9180f5f`
- Local inspection clone (shallow) used for discovery:
  - `/home/ubuntu/.openclaw/workspace/.tmp/sx-evm`

## What’s inside (relevant for later phases)
- Execution strategies: `src/execution-strategies/*.sol`
- Proposal validation strategies: `src/proposal-validation-strategies/*.sol`
- Interfaces:
  - `src/interfaces/IExecutionStrategy.sol`
  - `src/interfaces/IProposalValidationStrategy.sol`
  - `src/interfaces/ISpace.sol`
- Core Space contract: `src/Space.sol`

## Next task linkage
- T52: use `IExecutionStrategy` + strategy implementations to confirm call flow and `ProposalStatus` enum values.
- T95+: import these sources into Foundry as dependency (git submodule or vendored lib) and implement `SXArbitrationExecutionStrategy`.

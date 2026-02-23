# T53 — Wrapping Snapshot X execution strategy: safety assessment

Repo/evidence base:
- `lib/sx-evm` pinned at `c768f7a7c93ed79c1e63163762ddff40e9180f5f`

## Key finding
A naive “wrapper execution strategy” that calls an inner strategy via a normal external call is **not safe** (will revert) for most Snapshot X strategies, because strategies restrict `execute(...)` with `onlySpace` (Space whitelist) and expect `msg.sender` to be the **Space**.

- `Space.execute(...)` calls `proposal.executionStrategy.execute(...)` directly, so `msg.sender` in the strategy is the Space. (`src/Space.sol`)
- Many strategies are declared `external override onlySpace` (e.g. timelock strategies, AvatarExecutionStrategy). (`src/execution-strategies/**`) 
- `onlySpace` checks `spaces[msg.sender]` in `SpaceManager`.

If a wrapper strategy `W` is used as `proposal.executionStrategy`:
- Space → calls `W.execute(...)` (passes `onlySpace` in `W` if `W`’s own `SpaceManager` whitelist includes the Space).
- But then `W` → calls `Inner.execute(...)` as an external call, and **now `msg.sender` is `W`**, not the Space, so `Inner.onlySpace` fails.

## Implications
- **Simple composition** (wrapper calling inner strategy) fails unless the inner strategy has no `onlySpace`-style sender restriction.
- **delegatecall** could preserve `msg.sender=Space`, but would run inner code in wrapper storage context; that effectively requires storage-layout compatibility and is equivalent-risk to forking/embedding the strategy.

## Recommendation
For arbitration gating (T96/T97), plan on **forking / copying the relevant Snapshot X strategy source** (or re-implementing the needed parts) rather than wrapping via external calls.

## Pointers
- Interface: `src/interfaces/IExecutionStrategy.sol`
- Space uses strategy:
  - `getProposalStatus()` delegates to `proposal.executionStrategy.getProposalStatus(...)`
  - `execute()` delegates to `proposal.executionStrategy.execute(...)`
- Guard: `src/utils/SpaceManager.sol` (`onlySpace`)

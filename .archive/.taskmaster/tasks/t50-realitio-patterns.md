# T50 — Realitio/RealityETH patterns to copy (withdraw accounting + finalize semantics)

Source: `repos/futarchy-fi/FAO/lib/reality-eth-monorepo/packages/contracts/flat/RealityETH_ERC20-3.2.sol`
(commit pinned in T49)

## 1) Withdraw accounting pattern (pull payments)

### Internal credit ledger
RealityETH uses a `BalanceHolder` base contract with an internal ledger:

- `mapping(address => uint256) public balanceOf;`

Funds owed are **credited** to `balanceOf[payee]` and later **withdrawn** by the payee.

### Withdraw implementation (checks-effects-interactions)
The withdraw is implemented as:

```solidity
function withdraw() public {
    uint256 bal = balanceOf[msg.sender];
    balanceOf[msg.sender] = 0;
    require(token.transfer(msg.sender, bal));
    emit LogWithdraw(msg.sender, bal);
}
```

Key aspects to mirror in `FutarchyArbitration.withdraw()`:
- **Effects before interactions**: set withdrawable balance to 0 before calling token transfer.
- **No partial withdraw**: withdraw all credited funds for `msg.sender` in one call.
- **Event** emitted after successful transfer.

### “Use internal balance first” when charging users
When the system needs to collect tokens from a user, it first consumes any internal credit balance and only then pulls the remainder via `transferFrom`:

- `_deductTokensOrRevert(tokens)`
  - if `balanceOf[msg.sender] >= tokens`, decrement the ledger and return
  - else zero the ledger and `transferFrom(msg.sender, address(this), remainder)`

This is useful if FutarchyArbitration ever allows re-using prior refunds/credits to post new bonds.

### Crediting winnings
Payouts are credited via:

```solidity
function _payPayee(bytes32 question_id, address payee, uint256 value) internal {
    balanceOf[payee] = balanceOf[payee] + value;
    emit LogClaim(question_id, payee, value);
}
```

This cleanly separates:
- **settlement logic** (computing `value`)
- **payment** (credit + withdraw)

In FutarchyArbitration we want a similar split:
- `withdrawable[addr] += amount`
- later `withdraw()` handles token transfer

## 2) Finalization semantics pattern

RealityETH uses `finalize_ts` as the key state variable for “final answer” timing.

### Meaning of finalize_ts
Constants:
- `UNANSWERED = 0`

Semantics:
- `finalize_ts == UNANSWERED` implies **no answer yet**.
- When the “best answer” changes normally, it sets:
  - `finalize_ts = now + timeout`
- When arbitrator finalizes, it sets:
  - `finalize_ts = now` (immediate finalization)

Implementation:
- `_updateCurrentAnswer(question_id, answer)`:
  - `best_answer = answer`
  - `finalize_ts = now + timeout`
- `_updateCurrentAnswerByArbitrator(question_id, answer)`:
  - `best_answer = answer`
  - `finalize_ts = now`

### “Finalized” predicate includes arbitration pending gate
A question is finalized iff:

```solidity
return (!is_pending_arbitration
    && finalize_ts > UNANSWERED
    && finalize_ts <= now);
```

So even if the timestamp has passed, if arbitration is pending it is not finalized.

### How this maps to FutarchyArbitration
Your spec’s arbitration proposal model is different, but two key ideas translate:

1) **Single source of truth for finalization**
   - Keep a single state variable indicating whether the proposal is “settled” and when.
   - Avoid ambiguous “finalization” derived from multiple fields.

2) **Timeout-based settlement**
   - RealityETH sets a deadline on each best-answer update: `finalize_ts = now + timeout`.
   - In FutarchyArbitration, when a flip occurs (YES↔NO), the spec says “timestamp reset”.
   - That is analogous: reset a “deadline” each time the state flips.

## 3) Bond-chain payout pattern (relevant to ‘withdraw accounting’)

While FutarchyArbitration’s bond rules differ, RealityETH’s `claimWinnings()` provides a proven approach for *incremental settlement without iterating unbounded history in one tx*:

- Processes reverse answer history with authenticated hash chain
- Supports splitting over multiple txs via `question_claims[question_id]` state:
  - `payee`, `last_bond`, `queued_funds`
- Credits `balanceOf[payee]` as soon as payee is known, to reduce gas/iteration pressure

If FutarchyArbitration ever needs to handle long flip histories or many participants, a similar “cursor + queued_funds + withdrawable credit” approach avoids O(n) settlement in one go.

## 4) Concrete snippets worth copying verbatim (structure, not names)

- `withdraw()` checks-effects-interactions.
- `_payPayee()` / credit-then-withdraw architecture.
- `isFinalized()` style predicate: include both “deadline reached” and “not in a pending override state”.

---

Next: use these patterns while implementing T62 withdraw() and timeout settlement logic (T61) in FutarchyArbitration.

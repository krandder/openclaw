# T377 — FAOSale Dashboard: Verification Checklist + Operator Runbook

Date: 2026-02-23 (UTC)
Task: T377
Depends on: T373 (contract inventory), T374 (data model + refresh policy)
Chain: Gnosis (chainId 100)
RPC: `https://rpc.gnosischain.com`

---

## Part A: Verification Checklist

Run this checklist after any dashboard deployment, address update, or snapshot refresh code change. All checks use `cast` (Foundry) against the live Gnosis RPC.

### A1. Address Connectivity (must all pass)

```bash
RPC="https://rpc.gnosischain.com"

# 1. FAOToken responds to symbol()
cast call 0x9494C281a02c9ae5f72b224B514793ad2DD8cA17 "symbol()(string)" --rpc-url $RPC
# Expected: "FAO"

# 2. FAOSale responds to admin()
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "admin()(address)" --rpc-url $RPC
# Expected: non-zero address

# 3. LiquidityManager responds to owner()
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "owner()(address)" --rpc-url $RPC
# Expected: non-zero address

# 4. ProposalSource responds to officialProposer()
cast call 0x638A32b9EF2588CEcDf148135899Acc882aA1CC2 "officialProposer()(address)" --rpc-url $RPC
# Expected: non-zero address
```

**Pass criteria:** All 4 return valid data without revert.
**Fail action:** If any revert with "fallback not allowed" — **wrong address**. Cross-check against `fao/.local/cycle-1-2-2026-02-13.json`.

### A2. Cross-reference Linkages

```bash
# 5. FAOSale.TOKEN() matches FAOToken address
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "TOKEN()(address)" --rpc-url $RPC
# Expected: 0x9494C281a02c9ae5f72b224B514793ad2DD8cA17

# 6. LiquidityManager.FAO_TOKEN() matches FAOToken address
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "FAO_TOKEN()(address)" --rpc-url $RPC
# Expected: 0x9494C281a02c9ae5f72b224B514793ad2DD8cA17

# 7. LiquidityManager.SALE() matches FAOSale address
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "SALE()(address)" --rpc-url $RPC
# Expected: 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2

# 8. LiquidityManager.PROPOSAL_SOURCE() matches ProposalSource address
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "PROPOSAL_SOURCE()(address)" --rpc-url $RPC
# Expected: 0x638A32b9EF2588CEcDf148135899Acc882aA1CC2
```

**Pass criteria:** All 4 cross-references match the T373 inventory addresses.
**Fail action:** Address mismatch indicates a deployment discrepancy — escalate to Kas.

### A3. Snapshot Data Integrity

After a snapshot refresh, verify these fields against direct RPC calls:

```bash
# 9. Token total supply
cast call 0x9494C281a02c9ae5f72b224B514793ad2DD8cA17 "totalSupply()(uint256)" --rpc-url $RPC
# Compare against: snapshot.token.totalSupplyRaw

# 10. Sale total amount raised
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "totalAmountRaised()(uint256)" --rpc-url $RPC
# Compare against: snapshot.sale.totalAmountRaisedWei

# 11. Current price
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "currentPriceWeiPerToken()(uint256)" --rpc-url $RPC
# Compare against: snapshot.sale.currentPriceWeiPerToken

# 12. LP total managed liquidity
cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "totalManagedLiquidity()(uint256)" --rpc-url $RPC
# Compare against: snapshot.liquidity.totalManagedLiquidity

# 13. Sale ETH treasury balance
cast balance 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 --rpc-url $RPC
# Compare against: snapshot.sale.treasuryEthBalanceWei
```

**Pass criteria:** Snapshot values match RPC values (allow for block timing drift — verify `meta.lastBlockNumber` is within 10 blocks of current).
**Fail action:** Mismatch > 1% on any value indicates a refresh bug or stale snapshot.

### A4. Phase Derivation Check

Verify the dashboard-derived `salePhase` matches manual derivation:

```bash
# 14. Read phase inputs
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "saleStart()(uint256)" --rpc-url $RPC
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "initialPhaseFinalized()(bool)" --rpc-url $RPC
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "longTargetReachedAt()(uint256)" --rpc-url $RPC
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "initialPhaseEnd()(uint256)" --rpc-url $RPC
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "initialTokensSold()(uint256)" --rpc-url $RPC
cast call 0x38FF65E8839B581b5ad12383d93206AFcF38D4b2 "MIN_INITIAL_PHASE_SOLD()(uint256)" --rpc-url $RPC
```

Derive phase per T374 state machine:
- `saleStart == 0` → `NOT_STARTED`
- `saleStart > 0 && !finalized && now < initialPhaseEnd` → `INITIAL_PHASE`
- `saleStart > 0 && !finalized && now >= initialPhaseEnd && tokensSold >= min` → `INITIAL_ENDED_PENDING`
- `saleStart > 0 && !finalized && now >= initialPhaseEnd && tokensSold < min` → `INITIAL_FAILED`
- `finalized && longTarget == 0` → `BONDING_CURVE`
- `finalized && longTarget > 0 && now <= longTarget + 365d` → `LONG_TARGET_REACHED`
- `finalized && longTarget > 0 && now > longTarget + 365d` → `SALE_CLOSED`

**Pass criteria:** Dashboard `salePhase` matches manual derivation.

### A5. Error State Check

```bash
# 15. Verify no "fallback not allowed" errors in snapshot
python3 -c "
import json
with open('data/task-dashboard/faosale_snapshot.json') as f:
    snap = json.load(f)
errors = snap.get('meta', {}).get('errors', [])
fallback_errors = [e for e in errors if 'fallback' in e.get('message', '')]
print(f'Total errors: {len(errors)}')
print(f'Fallback errors: {len(fallback_errors)}')
for e in fallback_errors:
    print(f'  - {e[\"source\"]}: {e[\"message\"][:80]}')
if fallback_errors:
    print('FAIL: Fallback errors indicate wrong contract addresses')
else:
    print('PASS')
"
```

**Pass criteria:** Zero fallback errors.
**Fail action:** Update addresses per T373 inventory.

---

## Part B: Operator Runbook

### B1. Routine: Verify Dashboard Health

**When:** Daily check or after any infrastructure change.
**Time:** ~5 minutes.

1. Open dashboard (or check snapshot file):
   ```bash
   cat data/task-dashboard/faosale_snapshot.json | python3 -m json.tool | head -20
   ```

2. Check freshness:
   - `meta.lastRefreshedAt` should be within expected cadence (see T374 Section 3)
   - `meta.stale` should be `false`
   - `meta.errors` array should be empty

3. Check phase sanity:
   - `sale.salePhase` should match expected state
   - If `NOT_STARTED`: verify with team whether sale launch is pending

4. Check liquidity:
   - `liquidity.emergencyExitExecuted` should be `false` (unless intentional)
   - `liquidity.emergencyExitArmedAt` should be `0` (unless intentional)

### B2. Routine: Update Addresses After Redeployment

**When:** After a new contract deployment cycle.
**Time:** ~15 minutes.

1. Identify new deployment record:
   ```bash
   ls -la ~/fao/.local/cycle-*.json ~/fao/.local/liquidity-stack-*.json
   ```

2. Extract new addresses:
   ```bash
   python3 -c "
   import json
   with open('/home/ubuntu/fao/.local/cycle-1-2-2026-02-13.json') as f:
       data = json.load(f)
   for k, v in data.items():
       if isinstance(v, str) and v.startswith('0x'):
           print(f'{k}: {v}')
   "
   ```

3. Update snapshot config (addresses section in `faosale_snapshot.json` or config source).

4. Run verification checklist A1–A5 above.

5. Confirm cross-references match (A2) — this catches deployment ordering issues.

### B3. Incident: Snapshot Shows All Zeros

**Symptom:** `sale.*` fields are all zero, `meta.errors` has reverts.
**Root causes (in order of likelihood):**

1. **Wrong addresses** — most common. Check for "fallback not allowed" errors.
   - Fix: Update to current deployment addresses per T373.

2. **Sale not started** — `saleStart == 0` is valid pre-launch state.
   - Fix: Confirm with team. Display "NOT_STARTED" phase.

3. **RPC endpoint down** — connection timeouts.
   - Fix: Try alternate RPC: `https://gnosis-rpc.publicnode.com` or `https://rpc.ankr.com/gnosis`.

### B4. Incident: Snapshot Stale (meta.stale = true)

**Symptom:** `meta.lastRefreshedAt` is old, `meta.stale` is `true`.
**Root causes:**

1. **Refresh script crashed** — check process/cron:
   ```bash
   systemctl --user status faosale-refresh.service 2>/dev/null || echo "No systemd unit"
   ps aux | grep faosale
   ```

2. **RPC rate-limited** — check for 429 errors in logs.
   - Fix: Reduce polling frequency or switch RPC endpoint.

3. **Host safety mode** — check if host_safety_probe has triggered safe mode:
   ```bash
   python3 scripts/host_safety_probe.py --json 2>/dev/null | python3 -m json.tool
   ```

### B5. Incident: Emergency Exit Armed

**Symptom:** `liquidity.emergencyExitArmedAt > 0`.
**Severity:** HIGH — potential liquidity drain in progress.

1. Check countdown:
   ```bash
   cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "emergencyExitArmedAt()(uint256)" --rpc-url https://rpc.gnosischain.com
   cast call 0x9D7692738a4d323338b9007d65d7F79e013B3476 "emergencyExitReady()(bool)" --rpc-url https://rpc.gnosischain.com
   ```

2. If `emergencyExitReady() == true`: execution is imminent or possible. **Alert Kas immediately.**

3. If armed but not ready: `EMERGENCY_EXIT_DELAY` is 2 days. Calculate time remaining:
   ```
   executableAt = emergencyExitArmedAt + 172800  (2 days in seconds)
   ```

4. Check who armed it — review recent transactions on the LiquidityManager contract via block explorer.

### B6. Incident: Phase Mismatch

**Symptom:** Dashboard shows different phase than expected.
**Diagnostic:**

1. Run A4 (Phase Derivation Check) manually.
2. Compare dashboard phase vs manual derivation.
3. Common causes:
   - **`INITIAL_ENDED_PENDING`**: Phase timer expired but no `buy()` has triggered finalization. This is expected — not a bug.
   - **`INITIAL_FAILED`**: `initialTokensSold < MIN_INITIAL_PHASE_SOLD` when time expired. Check if ragequits reduced the count below threshold.

### B7. Periodic: Full Verification Run

**When:** Weekly or after any dashboard code change.
**Time:** ~15 minutes.

Run the complete checklist:

```bash
# Save this as scripts/faosale_verify.sh for repeatability
echo "=== A1: Address Connectivity ==="
# ... (paste A1 commands)

echo "=== A2: Cross-reference Linkages ==="
# ... (paste A2 commands)

echo "=== A3: Snapshot Data Integrity ==="
# ... (paste A3 commands)

echo "=== A4: Phase Derivation ==="
# ... (paste A4 commands)

echo "=== A5: Error State ==="
# ... (paste A5 command)
```

Record results in daily memory file with pass/fail per section.

---

## Part C: Quick Reference

### Contract Addresses (2026-02-13 deployment)

| Contract | Address |
|----------|---------|
| FAOToken | `0x9494C281a02c9ae5f72b224B514793ad2DD8cA17` |
| FAOSale | `0x38FF65E8839B581b5ad12383d93206AFcF38D4b2` |
| LiquidityManager | `0x9D7692738a4d323338b9007d65d7F79e013B3476` |
| ProposalSource | `0x638A32b9EF2588CEcDf148135899Acc882aA1CC2` |
| WXDAI | `0xe91D153E0b41518A2Ce8Dd3D7944Fa863463a97d` |

### Alternate RPCs (if primary is down)

| Provider | URL |
|----------|-----|
| Gnosis official | `https://rpc.gnosischain.com` |
| PublicNode | `https://gnosis-rpc.publicnode.com` |
| Ankr | `https://rpc.ankr.com/gnosis` |
| BlockPI | `https://gnosis.blockpi.network/v1/rpc/public` |

### Escalation

| Severity | Condition | Action |
|----------|-----------|--------|
| LOW | Snapshot stale < 1 hour | Auto-retry, log |
| MEDIUM | All values zero / repeated RPC errors | Check addresses + RPC, alert in daily report |
| HIGH | Emergency exit armed | Alert Kas immediately |
| CRITICAL | Emergency exit executed | Alert Kas + log incident in 5WHY.md |

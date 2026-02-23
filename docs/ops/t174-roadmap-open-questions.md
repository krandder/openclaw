# T174 — Roadmap + Open Questions (post cleanup/CI)

## Current state snapshot (2026-02-18 UTC)
- **T172 (blocked):** CI still failing at `Run Forge fmt`; prior fix commit exists but branch cannot be updated with current token scope.
- **T173 (blocked):** local regression passed, but review freeze depends on green CI.
- **T147/T333 (stuck/blocked):** progress ping + host safety monitor stabilization still unresolved.
- **T323 (blocked):** network hardening split-A cannot proceed without AWS credentials/role for SG inventory.
- **T324 (pending):** split-B depends on T323 completion.
- **T233 (blocked/high):** browser-control hardening still pending and remains top-priority unresolved item.

## Proposed execution roadmap (dependency-aware)
1. **Unblock CI lane first (T172 → T173)**
   - Dependency: token/maintainer push capability with workflow scope.
   - Action: push formatting fix, rerun PR checks, archive run IDs/artifacts.
   - Exit: CI green + T173 review checkpoint frozen.

2. **Run root-blocker sweep (T360) with strict focus on unblockables**
   - Resolve blockers with immediate external dependencies (CI token scope, AWS SG read access, browser token mismatch context).
   - Convert unresolved items to explicit dependency tickets with owner + due signal.

3. **Stabilization lane (T147/T333)**
   - Reproduce timeout signatures from latest telemetry.
   - Apply bounded fix and verify with at least one clean cycle from worker + safety monitor.
   - Exit: no repeated timeout signature across consecutive runs.

4. **Network hardening lane (T323 → T324)**
   - Once AWS read credentials are available, generate SG snapshot + exact authorize/revoke rollback command set.
   - Execute split-B integration only after split-A evidence is complete.

5. **Browser control restoration (T233)**
   - After core CI/stability blockers are out of red status, prioritize gateway device-token mismatch hardening and retest full browser control path.

## Open questions requiring external input
1. **CI auth:** Who can provide/push with a token that includes workflow scope for the target PR branch?
2. **AWS access:** Which IAM role/user should be attached for `ec2:DescribeInstances` + `ec2:DescribeSecurityGroups` on this host?
3. **Priority tradeoff:** Should T233 browser-control restoration preempt T147 stabilization if both remain blocked after CI unblocks?
4. **Maintenance window:** What is the approved window for any restart-sensitive actions tied to infra hardening follow-ups?

## Done criteria for T174
- Roadmap published with ordered lanes and clear dependency gates.
- Open questions documented as actionable dependency requests.
- Next runnable task remains deterministic from Taskmaster after this planning handoff.

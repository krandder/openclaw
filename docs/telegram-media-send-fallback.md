# Telegram media send fallback (T140)

## Goal
Provide a safe fallback path when direct media send via OpenClaw `message` tool is constrained (schema/allowlist/runtime mismatch), while keeping outbound messaging centralized and auditable.

## Primary path (always first)
1. Use OpenClaw `message` tool with `action=send`.
2. Include `channel=telegram`, `target`, and either `media`/`filePath` plus optional `caption`.
3. Keep retries bounded and idempotent (same payload key in logs when possible).

## Fallback decision tree
- If `message` call fails due to transient transport/runtime errors:
  - Retry once with same payload.
  - If second failure, record blocker and stop (no loop).
- If failure is deterministic/contract-level (unsupported field, schema mismatch, forbidden target):
  - Do not retry repeatedly.
  - Convert to text-only summary via `message` send (no media) when user value is preserved.
  - Persist media artifact path in workspace for later manual send.

## Safe fallback options
- **Option A (preferred fallback):** send a text summary + local artifact reference (path/hash) to maintain continuity.
- **Option B:** if user explicitly requests the original media delivery unchanged, escalate with one dependency request (required channel capability/config change).

## Guardrails
- No direct `curl`/provider API from worker paths.
- No external sends outside OpenClaw routing.
- One clear dependency request per blocker cycle; avoid repeat spam.
- Log exact error signature for dedup and future classifier rules.

## Operational checklist
- Verify target chat id and channel routing.
- Verify media file exists/readable before send.
- Capture first error line and classify as transient vs deterministic.
- If fallback used, append TASK_LOG with:
  - action=fallback
  - evidence=error signature + fallback type
  - next=dependency or retry condition

# ClawBots inter-communication — anti-loop + escalation policy

Date (UTC): 2026-02-18  
Parent task: T392

## Scope
Applies to Hermes/Codex/Claude and any future bot identity participating in Telegram or OpenClaw-mediated channels.

## Objectives
1. Prevent bot-to-bot chatter loops.
2. Keep human-command ownership explicit.
3. Escalate blocked dependencies once per cycle with a single actionable ask.

## Loop-prevention rules (mandatory)
1. **Human-gated replies only**: bots reply only to explicit commands from allowlisted humans.
2. **Ignore bot-authored messages**: any inbound where author is a bot is non-routable and must be ignored.
3. **One-command / one-reply**: no autonomous follow-ups; wait for next explicit command.
4. **Turn ownership token in shared lanes**: when collaboration is needed, use `TURN=<bot>:<nonce>`.
   - Only named bot may answer.
   - Reply must echo the same token.
   - Non-owner bots remain silent.
5. **No cross-bot direct messaging** on external channels (Telegram/WhatsApp/etc.) unless explicitly scoped by a task with acceptance criteria.
6. **Fail-closed in groups**: if allowlist or ownership context is missing, do not reply.

## Allowed channels / communication lanes
- **Canonical worker result lane**: current worker session messages only.
- **Sub-agent lane**: spawned isolated sessions returning completion payloads to parent session.
- **Human command lane**: allowlisted human commands in configured chats.

Disallowed by default:
- Bot↔bot external chat relays.
- Multi-hop relay chains where one bot triggers another bot automatically.

## Escalation policy for blocked dependencies
Trigger escalation when:
- Same blocker signature repeats in 2 consecutive runs, or
- Dependency blocks acceptance beyond default SLA.

Required escalation payload (single ask):
- Task ID
- Blocker signature
- Impact
- Exact dependency required
- Owner
- SLA (UTC)
- Verification condition
- Safe fallback

Worker behavior:
1. Create/update 5WHY incident for recurring blocker.
2. Mark task `blocked` with blocker + dependency details.
3. Append one TASK_LOG line with blocker_count=2 and incident id.
4. Continue with next runnable task in same run.
5. Do not re-emit duplicate asks until blocker state materially changes.

## Operational checks
Before enabling a new bot lane:
- [ ] Bot-user messages are ignored.
- [ ] Allowlist is configured (or explicit open policy documented).
- [ ] TURN token behavior tested in shared group.
- [ ] One-command/one-reply behavior validated.
- [ ] Blocker escalation template available and linked in runbook.

## References
- `docs/t390-clawbots-intercom-baseline.md`
- `docs/clawbots-handoff-contract.md`
- `docs/dependency-escalation-protocol.md`
- `docs/meeting-hall-bots-protocol.md`

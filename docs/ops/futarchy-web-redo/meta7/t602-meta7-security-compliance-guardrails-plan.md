# T602 — META-7 Security, Compliance, and Guardrails Plan

Date: 2026-02-26
Parent task: T602
Program: Futarchy Web Redo
Source: `/tmp/futarchy-web-redo-epic-meta-tasks.md`

## Objective

Reduce operational and product risk before scale via explicit security controls, compliance posture, and incident-readiness guardrails.

## Spawned Child Tasks

- **T713** — WEBREDO-M7-01: Threat model all write paths
- **T714** — WEBREDO-M7-02: Signer permissions + role gate validation
- **T715** — WEBREDO-M7-03: Front-end transaction intent verification layer
- **T716** — WEBREDO-M7-04: Anti-phishing UI patterns for signature prompts
- **T717** — WEBREDO-M7-05: CSP/frame-ancestor/Safe embedding policies
- **T718** — WEBREDO-M7-06: Dependency vulnerability scanning + patch policy
- **T719** — WEBREDO-M7-07: Secret handling policy (client/server boundary)
- **T720** — WEBREDO-M7-08: Abuse and rate controls for APIs
- **T721** — WEBREDO-M7-09: Legal disclaimers + jurisdiction warnings
- **T722** — WEBREDO-M7-10: Incident-response checklist + comms template

## Execution Waves

### Wave A — Core risk model and permissions
- T713, T714, T719
- Goal: establish threat model, permission boundaries, and secret hygiene baseline.

### Wave B — Product-facing hardening controls
- T715, T716, T717, T720
- Goal: secure transaction UX and runtime attack surface controls.

### Wave C — Governance, legal, and response readiness
- T718, T721, T722
- Goal: vulnerability lifecycle governance, legal posture, and incident handling maturity.

## Guardrails

1. No write path is production-ready without threat model + signer/role validation.
2. User-facing transaction safety (intent verification + anti-phishing) is release-blocking.
3. Security controls must include rollout and rollback strategy (e.g., CSP report-only before enforce).
4. Incident communication templates must be ready before public launch/cutover.

## Completion Criteria for T602

T602 can move from review to done after:
- all child tasks T713–T722 are accepted,
- threat model, permissions, and secret policies are internally consistent,
- frontend/runtime hardening controls are implementation-ready,
- legal/comms/incident workflows are approved and operationally owned.

# T719 — Secret Handling Policy (Client/Server Boundary)

Date: 2026-02-28 UTC  
Task: T719  
Parent: T602 (META-7)

## Objective

Define a secret handling policy at client/server boundaries with explicit secret classification, approved storage/transit patterns, and actionable leak response + rotation runbook integration.

---

## 1) Scope and policy principles

In scope:
- browser/client-side handling boundaries,
- server-side secret storage and runtime access,
- service-to-service secret transit,
- operational credential lifecycle and emergency rotation.

Principles:
1. never expose server secrets to client runtime,
2. least-privilege access and time-bounded credentials,
3. encryption in transit and at rest for protected classes,
4. auditable access and rotation events,
5. fail closed on secret misuse or policy uncertainty.

---

## 2) Secret classification taxonomy

## 2.1 Secret classes

- **Class S0 — Public/Non-secret metadata**
  - examples: public endpoints, chain IDs, non-sensitive feature flags.
  - handling: no secret controls required.

- **Class S1 — Low-sensitivity operational tokens**
  - examples: non-privileged service identifiers with limited blast radius.
  - handling: protected storage; rotation recommended.

- **Class S2 — Standard sensitive credentials**
  - examples: API keys, service auth tokens, database creds with scoped access.
  - handling: vault-managed, encrypted at rest/transit, strict access controls.

- **Class S3 — High-sensitivity privileged secrets**
  - examples: signing keys, production admin tokens, break-glass credentials.
  - handling: HSM/multisig/secure enclave where possible, dual-control, shortest viable lifetime.

## 2.2 Classification rules

- every credential must be tagged with class (`S0-S3`) and owner.
- default classification for unknown secret types is `S2` until reviewed.
- secrets tied to write-path authorization or settlement safety are minimum `S3`.

Required metadata:
- `secret_id`
- `class`
- `owner`
- `environment_scope`
- `created_at`
- `rotation_interval`
- `last_rotated_at`

---

## 3) Allowed storage and transit patterns

## 3.1 Client/server boundary rules

Client-side MUST NOT store or process:
- `S2/S3` secrets,
- long-lived backend credentials,
- privileged admin tokens.

Client-side allowed only:
- user-held wallet secrets managed outside app (wallet provider boundary),
- short-lived session artifacts (non-replayable, scoped, expiring),
- `S0` public metadata.

Server-side responsibilities:
- mint short-lived scoped tokens for client interactions where needed,
- enforce server-side policy checks regardless of client controls,
- avoid embedding secrets in client bundles, source maps, or telemetry payloads.

## 3.2 Storage patterns (allowed)

Allowed:
- central secrets manager / vault for `S1-S3`,
- encrypted environment injection at runtime (no plaintext in repo),
- memory-only secret material where feasible for high-risk operations,
- dedicated key management service for signing credentials.

Disallowed:
- plaintext secrets in source control,
- secrets in client localStorage/sessionStorage for `S2/S3`,
- hardcoded secrets in container images,
- sharing production secrets across environments.

## 3.3 Transit patterns (allowed)

Required controls:
- TLS for all secret-bearing traffic,
- mTLS for sensitive service-to-service paths where available,
- scoped tokens with short TTL,
- request signing for high-privilege operations where applicable.

Disallowed transit behavior:
- secrets in query params,
- secrets in URL fragments,
- secrets in unredacted logs or analytics payloads,
- plain-text secret exchange over non-encrypted channels.

## 3.4 Logging and observability controls

- redact secrets before logging,
- mask token/key patterns in application and gateway logs,
- block telemetry events that contain secret-like payloads,
- alert on suspected secret pattern leakage in logs.

---

## 4) Rotation policy and lifecycle governance

## 4.1 Rotation intervals (defaults)

- `S1`: every 90 days
- `S2`: every 60 days
- `S3`: every 30 days (or shorter based on risk)

Mandatory rotation triggers:
- personnel access changes,
- suspected leak or misuse,
- key compromise indicators,
- environment breach incidents,
- cryptographic policy updates.

## 4.2 Rotation process

1. create replacement secret in approved manager,
2. validate secret in staging/canary path,
3. deploy phased cutover with rollback plan,
4. revoke old secret promptly after cutover,
5. verify no residual usage of retired credential,
6. update inventory metadata and audit trail.

## 4.3 Ownership model

- service owner: rotation execution and validation
- security owner: policy compliance and exception review
- platform/SRE owner: deployment sequencing and rollback readiness

---

## 5) Leak response and rotation runbook pointers

## 5.1 Leak detection signals

- secret detected in logs/telemetry,
- unauthorized credential usage alerts,
- scanner discovery of exposed secrets in repo/artifacts,
- anomaly in auth/access patterns.

## 5.2 Immediate response playbook

When leak is suspected/confirmed:
1. classify secret (`S1/S2/S3`) and determine blast radius,
2. revoke/disable exposed credential,
3. rotate to replacement credential,
4. apply temporary containment (rate-limit, scope reduction, feature gates),
5. investigate source of exposure,
6. communicate incident status to owners and reviewer.

Severity guidance:
- `S3` leak => immediate incident escalation and critical response.
- `S2` leak => high-priority response with same-day rotation.

## 5.3 Runbook pointers

Referenced runbook categories (to be linked in ops docs):
- credential leak incident runbook,
- emergency key rotation runbook,
- signer compromise response runbook,
- post-incident verification checklist.

## 5.4 Post-leak verification

Required checks:
- leaked credential no longer accepted,
- replacement credential validated,
- dependent services healthy,
- logs purged/redacted where feasible,
- root-cause and preventive actions documented.

---

## 6) Exceptions and risk acceptance

Exception conditions:
- technical limitation temporarily prevents ideal pattern,
- migration path in progress with bounded timeline,
- emergency operational need with compensating controls.

Exception requirements:
- explicit risk statement,
- compensating controls,
- approver (security + service owner),
- expiration date,
- remediation plan.

No permanent exception allowed for `S3` client exposure.

---

## 7) QA checklist

1. verify all known credentials classified (`S0-S3`) with owners
2. verify no `S2/S3` secrets in client bundles/storage
3. verify storage/transit controls match policy rules
4. verify secret redaction and leak detection controls in logs/telemetry
5. verify rotation intervals and trigger-based rotation workflows
6. verify leak response playbook and runbook links are operational

---

## 8) Acceptance mapping (T719)

- **Secret classification taxonomy**
  - Covered in section 2

- **Allowed storage/transit patterns**
  - Covered in section 3

- **Leak response and rotation runbook pointers**
  - Covered in section 5

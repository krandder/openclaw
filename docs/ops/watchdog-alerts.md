# Watchdog Alert Behavior

Updated: 2026-02-26 (T598)

## Goal

Reduce noisy repeated SLO alerts while preserving signal for state changes and incident tracking.

## Routing

Watchdog notifications are sent to **Status Updates** group (`-5270769777`) for routine operational alerts.
Urgent gateway/executor restart alerts are handled separately (urgent path).

## SLO alert policy (T598)

Watchdog now treats SLO failures as stateful conditions instead of stateless periodic alerts.

### 1) Classification

When `/api/slo` reports failed SLOs, each failure is classified as:

- **long-term**: key/window indicates `7d` / `168h` / `windowHours >= 72`
- **transient**: everything else

### 2) Transition-based notification

For each unique SLO key, watchdog stores open-failure state in:

- `data/watchdog-slo-alert-state.json`

Notifications are emitted only on transitions:

- **Breach** (newly failed): one alert
- **Recovery** (failed -> healthy): one alert

Repeated runs while the same SLO remains failed are **suppressed**.

### 3) Grouped messages

When transitions occur, watchdog groups entries by class and sends compact summary lines:

- `⚠️ SLO breach (long-term): ...`
- `⚠️ SLO breach (transient): ...`
- `✅ SLO recovered (long-term): ...`
- `✅ SLO recovered (transient): ...`

### 4) Logging/incidents retained

Even when notifications are suppressed, watchdog still:

- logs active SLO failure keys in watchdog logs
- emits incidents for active SLO failures (deduped by incident pipeline)
- emits recovery incident when SLOs recover

This preserves auditability for chronic issues without chat spam.

---

## Verification

```bash
# Syntax
bash -n scripts/watchdog.sh

# Dry-run (shows routing + grouped behavior)
scripts/watchdog.sh --dry-run --verbose

# State file should appear/update
cat data/watchdog-slo-alert-state.json
```

Expected:
- first breach of a key triggers one alert
- repeated runs with same open keys do not re-alert
- recovery of a previously-open key triggers one recovery alert

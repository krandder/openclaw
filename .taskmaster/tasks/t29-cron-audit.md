# T29 Cron / routing audit (2026-02-14)

Goal: identify remaining Telegram-facing cron jobs that can message Kas and might contribute to duplicate/confusing updates.

## Enabled jobs targeting Kas (1129753305)
- ef5d92b1 Tasks progress ping (every 60s)
  - delivery.mode=none
  - sends via `message(... silent=true)`
  - has outbound_dedup gate (300s)
- a79546d4 Task worker (every 5m)
  - delivery.mode=none
  - sends via `message(... silent=true)`
  - has outbound_dedup gate (600s)
- 6c273c8a Tasks digest (every 30m)
  - delivery.mode=none
  - sends via `message(... silent=true)`
  - has outbound_dedup gate (1800s)
- e44dba86 WhatsApp followups digest (daily 09:00 UTC)
  - delivery.mode=none
  - sends via `message(... silent=true)`
  - has outbound_dedup gate (3600s)

## Other enabled jobs that may message Kas
- 544fc9bb Daily GTD check-in (09:00 America/Sao_Paulo)
  - delivery.mode=announce (not using message tool/silent flag)
  - not part of progress/digest set, but still a Kas-facing message

## Disabled but noteworthy (historical noise potential if re-enabled)
- 4214bdeb Progress update (cron */2h)
  - delivery.mode=announce to telegram target=1129753305

## Next actions
1) Decide whether Kas-facing "announce" jobs should be migrated to message-tool delivery (silent or audible by intent) to keep all outbound under dedup + explicit silent control.
2) Start T34 (session routing audit) to ensure only one sessionKey/channel path posts progress updates.

# T34 — Session routing audit (orchestrator:main vs direct DM)

## Symptom
Kas sometimes received confusing/duplicate progress updates.

## Evidence
- `sessions_list` shows two Kas-facing Telegram contexts:
  - `agent:orchestrator:telegram:direct:1129753305` (deliveryContext.to=`telegram:1129753305`)
  - `agent:orchestrator:main` (deliveryContext.to=`1129753305`)

This indicates **two distinct routing identifiers** can hit the same peer, depending on whether the sender uses a normalized `telegram:<id>` target or a raw numeric id.

## Decision (canonical routing)
Canonical Kas DM target: **`telegram:1129753305`**.

Rule: all automated sends (cron reminders/progress digests) must use `target=telegram:1129753305` and set cron `delivery.to=telegram:1129753305`.

## Fix applied
- Updated enabled Kas-facing cron jobs delivery target normalization:
  - `ef5d92b1` Tasks progress ping: `delivery.to=telegram:1129753305` and payload now sends with `target=telegram:1129753305`.
  - `a79546d4` Task worker: `delivery.to=telegram:1129753305`.
  - `e44dba86` WhatsApp digest: `delivery.to=telegram:1129753305`.
  - `544fc9bb` Daily GTD check-in: `delivery.to=telegram:1129753305`.

## Remaining work / verification
- If any future cron/job uses `target=1129753305` (raw id), normalize it.
- Observe whether new duplicate progress messages cease; dedup gate (T33) remains in place as a backstop.

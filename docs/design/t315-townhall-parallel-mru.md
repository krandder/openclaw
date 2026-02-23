# T315 — Townhall Parallel Protocol MRU (Minimal Reproducible Unit)

## Goal
Create the smallest executable slice of the parallel-work protocol that can be verified without relying on `sessions_history`.

## MRU Scope
1. Spawn **exactly one** read-only sub-agent (`researcher`) for a bounded discovery prompt.
2. Immediately persist task→session mapping with `agent_map_update.py`.
3. Treat only completion payload delivered back into the current worker session as canonical.
4. Parent worker performs merge decision (accept/reject) and logs evidence.

## Required Sub-agent Deliverable Contract
- 5–10 line summary
- Optional unified diff text (`diff --git ...`) if proposing code
- Explicit next steps for parent worker

## Deterministic Verification
Run this command after mapping update:

```bash
python3 - <<'PY'
import json
p='/home/ubuntu/.openclaw/workspace/data/task-dashboard/agent_map.json'
m=json.load(open(p))
print(m.get('315'))
PY
```

Expected result:
- Non-empty mapping object for key `"315"`
- `sessionKey=<childSessionKey>`
- `label="T315 researcher"`

## Acceptance for Split A
Split A is complete when:
- MRU steps are documented (this file)
- Mapping verification command is defined and reproducible
- Parent workflow no longer depends on `sessions_history` for this slice

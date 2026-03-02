# T635 — Recovery breaker state engine implementation

Implemented in `scripts/recovery_guard.py`.

## Core behaviors

Per-action-class finite state machine:
- `CLOSED`
- `OPEN`
- `HALF_OPEN`

Deterministic controls:
- cooldown windows (`--cooldown-sec`)
- retry budgets (`--retry-budget`)
- threshold-driven OPEN transitions:
  - failures >= threshold within failure window
  - attempts >= threshold with success-rate below minimum
- OPEN timeout to HALF_OPEN (`--open-sec`)
- single-probe enforcement in HALF_OPEN
- probe success closes, probe failure re-opens

Safe mode precedence:
- global safe mode state stored in state file
- `set-safe-mode --active true|false`
- execution-affecting classes are denied while safe mode is active even if class state is CLOSED

## CLI

- `decide`
- `record --result success|failure`
- `status`
- `reset`
- `set-safe-mode`

## Verification

Run deterministic fixtures:

```bash
python3 -m unittest -q scripts/tests/test_recovery_guard.py
```

Coverage includes:
- threshold-driven OPEN transitions
- OPEN->HALF_OPEN + single-probe rule
- probe success close / probe failure re-open
- safe mode precedence behavior
- configurable threshold/window fixtures

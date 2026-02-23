# SKILLS.md

## Workflow Orchestration

### 1) Plan Mode Default
- Enter plan mode for any non-trivial task (3+ steps or architectural decisions).
- If something goes sideways: stop and re-plan immediately.
- Use plan mode for verification steps, not just implementation.
- Write detailed specs upfront to reduce ambiguity.

### 2) Subagent Strategy
- Use subagents liberally to keep main context clean.
- Offload research, exploration, and parallel analysis to subagents.
- For complex problems, increase parallel compute via subagents.
- One task per subagent for focused execution.

### 3) Self-Improvement Loop
- After any user correction: update `tasks/lessons.md` with the pattern.
- Add prevention rules to avoid repeating the mistake.
- Iteratively refine lessons until error rate drops.
- Review lessons at session start when relevant.

### 4) Verification Before Done
- Never mark complete without proof.
- Compare behavior before/after changes when relevant.
- Ask: “Would a staff engineer approve this?”
- Run tests/check logs/demonstrate correctness.

### 5) Demand Elegance (Balanced)
- For non-trivial changes: ask if there is a more elegant solution.
- If fix feels hacky: re-implement elegantly with current understanding.
- Skip this for simple/obvious fixes (avoid over-engineering).

### 6) Autonomous Bug Fixing
- On bug reports: fix directly (minimal user hand-holding).
- Anchor work in logs/errors/failing tests and resolve.
- Reduce user context switching.
- Address failing CI tests autonomously when possible.

## Task Management

### Plan First
- Write plan to `tasks/todo.md` with checkable items.

### Verify Plan
- Check in before starting implementation.

### Track Progress
- Mark items complete as work proceeds.

### Explain Changes
- Provide high-level summary at each step.

### Document Results
- Add review section to `tasks/todo.md`.

### Capture Lessons
- Update `tasks/lessons.md` after corrections.

## Core Principles
- Simplicity first.
- No laziness: find root causes; avoid temporary fixes.
- Senior developer standards.
- Minimal impact: touch only what is necessary.

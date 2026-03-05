# CI Pipeline Plan

Add GitHub Actions CI to both `futarchy-fi/colony` and `futarchy-fi/taskcore` repos. Every PR gets automated checks before merge.

## Why

Currently zero CI on taskcore and outdated CI on colony. All quality relies on agent discipline — agents are expected to run tests before submitting, but nothing enforces this. PRs get merged with type errors, broken tests, and policy violations because there's no gate.

OpenAI's harness engineering: **if CI doesn't check it, it will break.**

### Current State

| Repo | CI exists? | What it checks | Last run | Issues |
|------|-----------|---------------|----------|--------|
| `futarchy-fi/colony` | Yes (`.github/workflows/ci.yml`) | JSON validity, symlinks, systemd syntax, Python compile, agent structure, critical files, optional forge build | 2026-02-26 (passing) | Stale checks: validates `.taskmaster/tasks/tasks.json` exists (archived), validates backward-compat symlinks (being removed by T888). No policy lint, no taskcore tests. |
| `futarchy-fi/taskcore` | **No** | Nothing | Never | Zero workflows. 115 core tests + 19 middle tests all pass. 5 type errors in `dashboard-api.ts` (being retired by T883). |

### What Needs Checking

| Check | Colony | Taskcore | Blocks PR? |
|-------|--------|----------|-----------|
| Policy linter (`--all`) | Yes | Yes (via colony scripts) | Yes |
| TypeScript typecheck (`tsc --noEmit`) | N/A (no TS in colony) | Yes | Yes |
| Core unit tests (`tsx --test core/test/*.test.ts`) | N/A | Yes (115 tests) | Yes |
| Middle integration tests (`tsx --test middle/test/*.test.ts`) | N/A | Yes (19 tests) | Yes |
| Python syntax check (`py_compile`) | Yes (exists) | N/A | Yes |
| JSON validity | Yes (exists) | N/A | Keep |
| Dependency direction lint | Yes (after T890) | Yes (after T890) | Yes |

## Design

### Taskcore CI (new): `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  typecheck:
    name: TypeScript type check
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '22'
          cache: 'npm'
      - run: npm ci
      - run: npx tsc --noEmit

  test-core:
    name: Core unit tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '22'
          cache: 'npm'
      - run: npm ci
      - run: npx tsx --test core/test/*.test.ts

  test-middle:
    name: Middle integration tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '22'
          cache: 'npm'
      - run: npm ci
      - run: npx tsx --test middle/test/*.test.ts
```

**Three parallel jobs** — typecheck, core tests, middle tests. Each runs independently so failures are isolated. Total CI time: ~60 seconds (the slowest job is middle tests at ~2s + setup overhead).

#### Handling `dashboard-api.ts` Type Errors

The 5 type errors are all in `middle/dashboard-api.ts`, which is being retired by T883 (dashboard API consolidation). Options:

- **Option A: Fix the 5 errors now** — trivial (add `?? ""` or `!` assertions). Unblocks CI immediately.
- **Option B: Exclude `dashboard-api.ts` from typecheck** — `tsc --noEmit` with a separate tsconfig that excludes it.
- **Option C: Wait for T883** — dashboard-api.ts gets deleted when sidecar is retired.

**Recommendation: Option A.** Fix the 5 errors (5 minutes of work). This gives us a clean `tsc --noEmit` from day one. If T883 happens first, the file is deleted and the issue resolves itself.

### Colony CI (upgrade existing): `.github/workflows/ci.yml`

The existing CI checks are useful but need updates:

#### Remove Stale Checks

| Check | Issue | Action |
|-------|-------|--------|
| "Check critical files exist" — validates `.taskmaster/tasks/tasks.json` | File is archived or will be replaced with error stub (T890) | Remove from critical files list |
| "Validate symlinks resolve" — checks backward-compat symlinks | Being removed by T888 | Remove entire check |
| "Validate build/test hooks" — optional forge build for `sx-evm/` | `sx-evm/` directory doesn't exist in repo | Remove (dead check) |
| Matrix: `ubuntu-latest` + `macos-latest` | Colony only runs on Ubuntu. macOS matrix wastes CI minutes. | Remove macOS from matrix |
| "Setup Foundry" step | Only needed for sx-evm forge build (removed above) | Remove |

#### Add New Checks

```yaml
  - name: Policy lint
    run: python3 scripts/lint/policy_lint.py --all

  - name: Dependency direction check
    run: python3 scripts/lint/policy_lint.py --all --rule dependency_direction
```

Both depend on T887 (policy linter) being implemented. Until then, these steps can be added as `continue-on-error: true` or gated behind a file existence check:

```yaml
  - name: Policy lint
    run: |
      if [ -f scripts/lint/policy_lint.py ]; then
        python3 scripts/lint/policy_lint.py --all
      else
        echo "Policy linter not yet implemented (T887). Skipping."
      fi
```

#### Updated Colony CI

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  validate:
    name: Validate
    runs-on: ubuntu-latest

    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Validate JSON files
        run: |
          echo "--- Checking JSON validity ---"
          FAIL=0
          for f in $(find . -name '*.json' \
            -not -path './.git/*' \
            -not -path './node_modules/*' \
            -not -path './core/node_modules/*' \
            -not -path './infra/secrets/*' \
            -not -path './.archive/*'); do
            if ! python3 -m json.tool "$f" > /dev/null 2>&1; then
              echo "FAIL: $f"
              FAIL=1
            fi
          done
          if [ $FAIL -eq 1 ]; then exit 1; fi
          echo "All JSON files valid"

      - name: Validate systemd units
        run: |
          FAIL=0
          for unit in infra/host/systemd/*.service infra/host/systemd/*.timer; do
            [ -f "$unit" ] || continue
            if ! grep -q '^\[' "$unit"; then
              echo "FAIL: $unit has no sections"
              FAIL=1
            fi
          done
          if [ $FAIL -eq 1 ]; then exit 1; fi
          echo "All systemd units valid"

      - name: Validate Python syntax
        run: |
          FAIL=0
          for f in $(find scripts/ -name '*.py' -not -path '*/tests/*' -not -path '*/__pycache__/*'); do
            if ! python3 -m py_compile "$f" 2>&1; then
              FAIL=1
            fi
          done
          if [ $FAIL -eq 1 ]; then exit 1; fi
          echo "All Python scripts compile"

      - name: Validate agent structure
        run: |
          FAIL=0
          for agent in hermes coder coder-lite analyst ceo overseer; do
            if [ ! -f "agents/$agent/IDENTITY.md" ]; then
              echo "MISS: agents/$agent/IDENTITY.md"
              FAIL=1
            fi
          done
          if [ $FAIL -eq 1 ]; then exit 1; fi
          echo "All agent structures valid"

      - name: Policy lint
        run: |
          if [ -f scripts/lint/policy_lint.py ]; then
            python3 scripts/lint/policy_lint.py --all
          else
            echo "SKIP: Policy linter not yet implemented"
          fi

      - name: Check critical files
        run: |
          for f in AGENTS.md README.md team/DELEGATION.md; do
            if [ ! -e "$f" ]; then
              echo "MISS: $f"
              exit 1
            fi
          done
          echo "Critical files present"
```

**Key changes from current CI:**
- Removed: macOS matrix, Foundry setup, symlink validation, sx-evm forge build, `.taskmaster/tasks/tasks.json` from critical files
- Added: Policy lint step (conditional on T887), `.archive/` exclusion from JSON validation
- Updated: Agent list (`orchestrator` → `ceo`, `overseer` added, `main` removed — match actual `agents/` directory)
- Simplified: Single Ubuntu job (no matrix)

### Taskcore CI from Colony Context

The taskcore repo (`futarchy-fi/taskcore`) gets its own CI workflow as shown above. But colony PRs that touch `core/` should also run taskcore tests. Since `core/` is a nested repo (not a submodule), this requires a separate CI step in colony:

```yaml
  taskcore:
    name: Taskcore checks
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '22'
      - name: Check if core/ changed
        id: core-changed
        run: |
          if git diff --name-only ${{ github.event.pull_request.base.sha }}..HEAD | grep -q '^core/'; then
            echo "changed=true" >> $GITHUB_OUTPUT
          else
            echo "changed=false" >> $GITHUB_OUTPUT
          fi
      - name: Install core dependencies
        if: steps.core-changed.outputs.changed == 'true'
        run: cd core && npm ci
      - name: Typecheck
        if: steps.core-changed.outputs.changed == 'true'
        run: cd core && npx tsc --noEmit
      - name: Core tests
        if: steps.core-changed.outputs.changed == 'true'
        run: cd core && npx tsx --test core/test/*.test.ts
      - name: Middle tests
        if: steps.core-changed.outputs.changed == 'true'
        run: cd core && npx tsx --test middle/test/*.test.ts
```

This only runs when `core/` files are touched in the PR, saving CI time on Python-only PRs.

### Branch Protection Updates

After CI is working, update branch protection rules to require checks:

**Colony (`futarchy-fi/colony`):**
- Required status check: `Validate`
- Required status check: `Taskcore checks` (only when core/ changed — use `paths` filter or make it optional)

**Taskcore (`futarchy-fi/taskcore`):**
- Required status checks: `TypeScript type check`, `Core unit tests`, `Middle integration tests`

Currently both repos have branch protection with "PR required, 0 approvals, no status checks." Adding status checks is the final step — only after CI is green and stable for a week.

## Implementation Steps

### Phase 1: Taskcore CI (independent, can go first)

1. Fix the 5 type errors in `core/middle/dashboard-api.ts` (or exclude if T883 is imminent)
2. Create `core/.github/workflows/ci.yml` with 3 jobs (typecheck, core tests, middle tests)
3. Push to a branch, open PR, verify all 3 jobs pass
4. Merge the workflow PR

### Phase 2: Colony CI Update (independent, can go first)

5. Update `.github/workflows/ci.yml`:
   - Remove macOS matrix, Foundry, symlink check, sx-evm, stale critical files
   - Add policy lint step (conditional on T887)
   - Add taskcore checks job (conditional on core/ changes)
   - Update agent list to match current agents/
6. Push to a branch, open PR, verify CI passes
7. Merge the workflow PR

### Phase 3: Branch Protection (after Phase 1+2 are stable)

8. Wait 1 week for CI to stabilize (no flaky failures)
9. Add required status checks to colony branch protection:
   - `Validate` (required)
10. Add required status checks to taskcore branch protection:
    - `TypeScript type check` (required)
    - `Core unit tests` (required)
    - `Middle integration tests` (required)

## CI Performance Budget

| Job | Expected time | Notes |
|-----|--------------|-------|
| Colony: Validate | ~30s | JSON scan + py_compile + policy lint |
| Colony: Taskcore checks | ~45s | npm ci + tsc + tests (only when core/ changed) |
| Taskcore: Typecheck | ~15s | tsc --noEmit |
| Taskcore: Core tests | ~20s | 115 tests in ~1.4s + setup |
| Taskcore: Middle tests | ~25s | 19 tests in ~1.7s + setup |

**Target:** All CI completes in under 90 seconds. No job should take more than 60 seconds. If it does, investigate.

GitHub Actions free tier: 2,000 minutes/month for private repos (colony is private). At ~2 min per PR × ~10 PRs/day = ~600 min/month. Well within limits.

Taskcore is public — unlimited CI minutes.

## What This Does NOT Include

- **Linting (eslint, ruff, black):** Not adding code style enforcement yet. Too much existing code to format. Can be added later with auto-fix.
- **Coverage reports:** Not needed yet. The 115+19 tests cover the critical paths.
- **Deploy automation:** CI does not deploy. Deployment is manual (workspace branch model).
- **E2E tests:** No end-to-end tests exist yet. CI only runs unit/integration tests.
- **Secret scanning:** GitHub's built-in secret scanning is already enabled on the org.

## Risk

**Very low.** CI is additive — it doesn't change any code, only adds validation. Worst case: a flaky test blocks a PR, which is fixed by re-running.

**Branch protection risk:** Adding required status checks could block emergency fixes if CI is down. Mitigation: admins can bypass on colony (rules-only protection). For taskcore, we'd need to temporarily disable the requirement.

**Rollback:** Delete the workflow files. Branch protection settings can be changed via GitHub UI in seconds.

## Dependencies

| Dependency | Required for | Can proceed without? |
|-----------|-------------|---------------------|
| T887 (policy linter) | Colony policy lint step | Yes — step is conditional, skips gracefully |
| T883 (dashboard-api consolidation) | Clean typecheck on taskcore | Yes — fix 5 errors manually or exclude file |
| T890 (structural guardrails) | Colony dependency direction check | Yes — included in policy lint, skips if not built |

All dependencies are soft — CI can be deployed immediately with conditional steps.

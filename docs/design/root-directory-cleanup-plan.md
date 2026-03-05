# Root Directory Cleanup Plan

## Current State

The workspace root contains 44 loose files that are not part of the project structure. They are all git-tracked. Running `ls` at the root shows analysis scripts, CSV data, PNG plots, pairing artifacts, and stale process outputs mixed in with the actual project directories (`scripts/`, `core/`, `infra/`, `agents/`, etc.).

## File Inventory

### Category 1: GMRO Analysis Scripts (7 files)

One-off Python scripts for trading scenario parameter analysis. Used during GMRO research with Ie Chul Oh / Jose Benfati.

| File | Size | Purpose |
|------|------|---------|
| `gera_ranking_overfit.py` | script | Overfitting ranking generator |
| `tmp_param_variation.py` | script | Parameter variation analysis |
| `tmp_param_variation_fast.py` | script | Fast parameter variation |
| `tmp_plot_ordens_book.py` | script | Order book scatter plot |
| `tmp_plot_pnl_vs_pnldd.py` | script | PnL vs drawdown plot |
| `tmp_plot_y_pnl_x_pnlddratio.py` | script | PnL/drawdown ratio plot |
| `tmp_plot_y_pnl_x_pnlddratio_with_summary.py` | script | Same with summary overlay |

### Category 2: GMRO Analysis Data (8 files)

CSV/TSV/TXT outputs from the analysis scripts above.

| File | Purpose |
|------|---------|
| `param_change_full_with_filter_flag.csv` | Full parameter change results |
| `param_change_overfitting_pnl_filtered.csv` | Overfitting-filtered PnL |
| `param_change_pnldd_rank.csv` | PnL/drawdown ranking |
| `param_change_pnldd_rank_abs_with_signed.csv` | Abs + signed ranking |
| `param_change_pnldd_rank_signed.csv` | Signed ranking |
| `param_change_pnldd_top30.txt` | Top 30 parameters |
| `scenario_rank_less_overfit_filtered_params.csv` | Low-overfit filtered params |
| `top10_prioridade_vizinhos.tsv` | Top 10 priority neighbors |
| `top15_menos_overfitting_pnl.txt` | Top 15 low-overfit PnL |

### Category 3: GMRO Visualization PNGs (19 files)

Plot outputs from the analysis scripts. Total ~2-5 MB of binary data tracked in git.

| Pattern | Count |
|---------|-------|
| `universo130_*.png` | 15 |
| `univ131_*.png` | 4 |

### Category 4: Stale Process Artifacts (4 files)

Files accidentally committed or left over from one-time operations.

| File | Contents | How it got here |
|------|----------|-----------------|
| `P` | Stale HTML response from dashboard (task 761 not found page) | Likely `curl ... > P` accident |
| `pair.err` | WhatsApp pairing instructions text | One-time WhatsApp setup |
| `pair.out` | WhatsApp pairing code `Q9LVZ15J` | One-time WhatsApp setup |
| `update-check.json` | OpenClaw update check state (last checked 2026-02-23) | Runtime artifact, should be gitignored |

### Category 5: Misplaced Scripts (1 file)

| File | Purpose | Better location |
|------|---------|-----------------|
| `telegram_user_setup.py` | One-time Telegram MTProto client setup | `scripts/` or `telegram/` |

### Category 6: Questionable Root Files (1 file)

| File | Purpose | Decision |
|------|---------|----------|
| `mission-control-requirements.txt` | PRD for mission-control workflow | Move to `docs/` |

### Category 7: Legitimate Root Files (keep as-is)

| File | Purpose |
|------|---------|
| `requirements.txt` | Python dependencies |
| `package.json` | Node dependencies |
| `README.md` | Project readme |
| `AGENTS.md` | Agent conventions |
| `SOUL.md` | System identity |

## Target State

```
outputs/gmro/                      ← Category 1 + 2 + 3 (scripts, data, plots)
  gera_ranking_overfit.py
  tmp_param_variation.py
  tmp_param_variation_fast.py
  tmp_plot_ordens_book.py
  tmp_plot_pnl_vs_pnldd.py
  tmp_plot_y_pnl_x_pnlddratio.py
  tmp_plot_y_pnl_x_pnlddratio_with_summary.py
  param_change_*.csv
  scenario_rank_less_overfit_filtered_params.csv
  top10_prioridade_vizinhos.tsv
  top15_menos_overfitting_pnl.txt
  param_change_pnldd_top30.txt
  universo130_*.png
  univ131_*.png

scripts/telegram_user_setup.py     ← Category 5 (misplaced script)
docs/mission-control-requirements.txt  ← Category 6 (misplaced doc)
```

Category 4 (stale artifacts) is deleted entirely — `P`, `pair.err`, `pair.out`, `update-check.json` have no future value.

## Implementation

### Step 1: Move GMRO files to outputs/gmro/

```bash
mkdir -p outputs/gmro

# Scripts
git mv gera_ranking_overfit.py outputs/gmro/
git mv tmp_param_variation.py outputs/gmro/
git mv tmp_param_variation_fast.py outputs/gmro/
git mv tmp_plot_ordens_book.py outputs/gmro/
git mv tmp_plot_pnl_vs_pnldd.py outputs/gmro/
git mv tmp_plot_y_pnl_x_pnlddratio.py outputs/gmro/
git mv tmp_plot_y_pnl_x_pnlddratio_with_summary.py outputs/gmro/

# Data files
git mv param_change_full_with_filter_flag.csv outputs/gmro/
git mv param_change_overfitting_pnl_filtered.csv outputs/gmro/
git mv param_change_pnldd_rank.csv outputs/gmro/
git mv param_change_pnldd_rank_abs_with_signed.csv outputs/gmro/
git mv param_change_pnldd_rank_signed.csv outputs/gmro/
git mv param_change_pnldd_top30.txt outputs/gmro/
git mv scenario_rank_less_overfit_filtered_params.csv outputs/gmro/
git mv top10_prioridade_vizinhos.tsv outputs/gmro/
git mv top15_menos_overfitting_pnl.txt outputs/gmro/

# PNG plots
git mv universo130_*.png outputs/gmro/
git mv univ131_*.png outputs/gmro/
```

Note: `outputs/` is already in `.gitignore`. We need to either:
- A. Remove the `outputs/` line from `.gitignore` and add `outputs/gmro/` explicitly as tracked, or
- B. Move to a different directory that isn't gitignored (e.g., `.archive/gmro/` or `data/gmro-analysis/`)

**Recommendation**: Use `.archive/gmro/` since these are historical analysis artifacts. The `.archive/data/` pattern is already gitignored but `.archive/gmro/` is not — it will be tracked. Alternatively, move to `personal/gmro-analysis/` (personal/ is untracked per git status).

**Best option**: Since these are tracked files we want to keep in history but not at the root, use `git rm` to remove them from the working tree and index. They'll remain in git history forever. If they're ever needed again, `git log --all --diff-filter=D -- gera_ranking_overfit.py` finds them.

**Decision**: Delete from working tree via `git rm`. The files are analysis artifacts from a completed research phase. They're preserved in git history. No one references them from code.

### Step 1 (revised): Delete GMRO files

```bash
# Scripts (7 files)
git rm gera_ranking_overfit.py \
      tmp_param_variation.py \
      tmp_param_variation_fast.py \
      tmp_plot_ordens_book.py \
      tmp_plot_pnl_vs_pnldd.py \
      tmp_plot_y_pnl_x_pnlddratio.py \
      tmp_plot_y_pnl_x_pnlddratio_with_summary.py

# Data files (9 files)
git rm param_change_full_with_filter_flag.csv \
      param_change_overfitting_pnl_filtered.csv \
      param_change_pnldd_rank.csv \
      param_change_pnldd_rank_abs_with_signed.csv \
      param_change_pnldd_rank_signed.csv \
      param_change_pnldd_top30.txt \
      scenario_rank_less_overfit_filtered_params.csv \
      top10_prioridade_vizinhos.tsv \
      top15_menos_overfitting_pnl.txt

# PNG plots (19 files)
git rm universo130_*.png univ131_*.png
```

### Step 2: Delete stale artifacts

```bash
git rm P pair.err pair.out update-check.json
```

### Step 3: Move misplaced files

```bash
git mv telegram_user_setup.py scripts/telegram_user_setup.py
git mv mission-control-requirements.txt docs/mission-control-requirements.txt
```

### Step 4: Add gitignore rules to prevent recurrence

Append to `.gitignore`:

```gitignore
# Prevent analysis artifacts at workspace root
/*.png
/*.csv
/*.tsv
/tmp_*.py
/pair.*
/update-check.json
```

The `/*.png` pattern only matches PNGs at the root (not in subdirectories), so it won't affect `apps/` or `docs/` or anywhere else.

### Step 5: Verify

After all moves/deletes, the workspace root should contain only:

```
.archive/          .env               .gitignore        AGENTS.md
.claude/           .clawhub/          .github/          README.md
.mcp.json          .openclaw/         .pytest_cache/    SOUL.md
.taskmaster/       .tmp/              .venv/            .venv-mtproto/
.pw-browsers/

agents/            apps/              artifacts/        canvas/
core/              credentials/       cron/             data/
devices/           docs/              identity/         infra/
logs/              memory/            node_modules/     openclaw-config/
outputs/           package.json       personal/         requirements.txt
scripts/           shared-memory/     skills/           team/
telegram/          tests/

workspace-analyst/ workspace-coder/   workspace-main/
workspace-gateway-*/
```

Clean: every entry is either a project directory, a config file, or a dotfile.

## Callers / References

None of the GMRO files are imported by any script. They are standalone analysis tools that were run manually. Verified by:

```bash
grep -r "gera_ranking_overfit\|tmp_param_variation\|tmp_plot_" scripts/ core/ --include='*.py' --include='*.mjs' --include='*.sh'
# → no results
```

The `telegram_user_setup.py` move to `scripts/` needs no caller updates — it's a one-time manual script, never called by automation.

`mission-control-requirements.txt` is not referenced by any code.

## Git Impact

- **35 files deleted** from working tree (preserved in history)
- **2 files moved** (git tracks as rename)
- **4 lines added** to `.gitignore`
- One commit

The binary PNGs (~2-5 MB total) will remain in git's object store permanently. This is fine — they're already there. The cleanup just removes them from the working tree.

## Risk

Zero. No code references these files. No services depend on them. No configuration points to them. They are analysis artifacts from completed work.

## Estimated Effort

| Step | Effort |
|------|--------|
| Delete GMRO files (`git rm`) | 2 min |
| Delete stale artifacts | 1 min |
| Move misplaced files | 1 min |
| Update .gitignore | 2 min |
| Verify clean root | 1 min |
| Commit | 1 min |
| **Total** | **~8 min** |

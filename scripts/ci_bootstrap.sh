#!/usr/bin/env bash
set -euo pipefail

# CI bootstrap helper for fresh clones.
# - ensures git submodules are initialized recursively
# - ensures forge/foundry is available
# - bootstraps sx-evm dependencies (openzeppelin)

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SX_EVM_DIR="${SX_EVM_DIR:-$ROOT_DIR/sx-evm}"

echo "[bootstrap] root=$ROOT_DIR"

if { [ -d "$ROOT_DIR/.git" ] || [ -f "$ROOT_DIR/.git" ]; } && git -C "$ROOT_DIR" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if [ -f "$ROOT_DIR/.gitmodules" ]; then
    echo "[bootstrap] initializing git submodules recursively"
    git -C "$ROOT_DIR" submodule sync --recursive
    git -C "$ROOT_DIR" submodule update --init --recursive
  else
    echo "[bootstrap] no .gitmodules found; skipping git submodule bootstrap"
  fi
else
  echo "[bootstrap] not a git worktree; skipping git submodule bootstrap"
fi

if ! command -v forge >/dev/null 2>&1; then
  echo "[bootstrap] foundry not present; installing"
  if command -v curl >/dev/null 2>&1; then
    curl -L https://foundry.paradigm.xyz | bash
    export PATH="$HOME/.foundry/bin:$PATH"
    if [ -x "$HOME/.foundry/bin/foundryup" ]; then
      "$HOME/.foundry/bin/foundryup"
      export PATH="$HOME/.foundry/bin:$PATH"
    fi
  else
    echo "[bootstrap] ERROR: curl missing; cannot install foundry" >&2
    exit 1
  fi
fi

if ! command -v forge >/dev/null 2>&1; then
  echo "[bootstrap] ERROR: forge unavailable after install" >&2
  exit 1
fi

echo "[bootstrap] foundry version: $(forge --version)"

if [ -d "$SX_EVM_DIR" ]; then
  echo "[bootstrap] sx-evm directory found: $SX_EVM_DIR"

  if [ -f "$SX_EVM_DIR/.gitmodules" ]; then
    git -C "$SX_EVM_DIR" submodule sync --recursive || true
    git -C "$SX_EVM_DIR" submodule update --init --recursive || true
  fi

  if [ -f "$SX_EVM_DIR/foundry.toml" ]; then
    echo "[bootstrap] installing sx-evm forge deps (openzeppelin)"
    (
      cd "$SX_EVM_DIR"
      if ! [ -d "lib/openzeppelin-contracts" ]; then
        forge install OpenZeppelin/openzeppelin-contracts --no-commit
      else
        echo "[bootstrap] openzeppelin-contracts already present"
      fi
    )

    if [ -f "$SX_EVM_DIR/foundry.toml" ]; then
      (
        cd "$SX_EVM_DIR"
        forge build || forge build -f foundry.toml
      )
    fi
  else
    echo "[bootstrap] no foundry.toml in sx-evm; skipping forge dep install"
  fi
else
  echo "[bootstrap] sx-evm directory missing at $SX_EVM_DIR; skipping"
fi

echo "[bootstrap] done"

#!/usr/bin/env bash
# Compatibility wrapper during the colony -> fleet rename rollout.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
exec "${SCRIPT_DIR}/validate-fleet.sh" "$@"

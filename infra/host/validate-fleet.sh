#!/usr/bin/env bash
# validate-fleet.sh — Manifest-driven health check for the fleet
#
# Reads infra/infrastructure-manifest.yaml and checks live state.
# Runs as ubuntu (no sudo needed except for system service checks).
#
# Usage:  bash infra/host/validate-fleet.sh
# Exit:   0 if all pass, 1 if any fail

set -uo pipefail

# ---------------------------------------------------------------------------
# Colors / counters
# ---------------------------------------------------------------------------
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

PASS_COUNT=0
FAIL_COUNT=0
WARN_COUNT=0

pass() { echo -e "  ${GREEN}PASS${NC}  $1"; ((PASS_COUNT++)); }
fail() { echo -e "  ${RED}FAIL${NC}  $1"; ((FAIL_COUNT++)); }
warn() { echo -e "  ${YELLOW}WARN${NC}  $1"; ((WARN_COUNT++)); }
section() { echo -e "\n${CYAN}${BOLD}[$1]${NC}"; }

# Safely get systemctl state (avoids stdout concatenation from || echo)
get_active() {
    local result
    result=$(systemctl "$@" is-active "$unit" 2>/dev/null) || result="inactive"
    echo "$result"
}
get_enabled() {
    local result
    result=$(systemctl "$@" is-enabled "$unit" 2>/dev/null) || result="not-found"
    echo "$result"
}

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
WORKSPACE="/home/ubuntu/.openclaw/workspace"
OPENCLAW_HOME="/home/ubuntu/.openclaw"
MANIFEST="${WORKSPACE}/infra/infrastructure-manifest.yaml"

if [ ! -f "${MANIFEST}" ]; then
    echo -e "${RED}ERROR: Manifest not found: ${MANIFEST}${NC}"
    exit 2
fi

# ---------------------------------------------------------------------------
# YAML parser — outputs name|expected lines for a given manifest section
# ---------------------------------------------------------------------------
VENV_PYTHON="${WORKSPACE}/.venv/bin/python"
[ -f "${VENV_PYTHON}" ] || VENV_PYTHON="python3"

manifest_entries() {
    local section="$1"
    "${VENV_PYTHON}" -c "
import yaml
with open('${MANIFEST}') as f:
    m = yaml.safe_load(f)
for e in m.get('$section', []):
    print(f\"{e['name']}|{e['expected']}\")
"
}

# ---------------------------------------------------------------------------
# 1. Binaries
# ---------------------------------------------------------------------------
section "1. Binaries"

check_bin() {
    local name="$1"
    local version_flag="${2:---version}"

    if command -v "$name" &>/dev/null; then
        local ver
        ver=$("$name" "$version_flag" 2>&1 | head -1)
        pass "$name ($ver)"
    else
        fail "$name not found in PATH"
    fi
}

check_bin node --version
check_bin npm --version
check_bin python3 --version
check_bin git --version
check_bin git-crypt --version
check_bin caddy version
check_bin tailscale --version
check_bin claude --version
check_bin openclaw --version
check_bin jq --version
check_bin curl --version

# Check npm-global binaries (may not be in PATH without bash profile)
for bin in pnpm yarn; do
    if command -v "$bin" &>/dev/null || [ -f "$HOME/.npm-global/bin/$bin" ]; then
        pass "$bin"
    else
        fail "$bin not found"
    fi
done

# Foundry
for bin in forge cast; do
    if command -v "$bin" &>/dev/null || [ -f "$HOME/.foundry/bin/$bin" ]; then
        pass "$bin"
    else
        fail "$bin not found"
    fi
done

# Node version check (should be v22.x)
NODE_VER=$(node --version 2>/dev/null) || NODE_VER="none"
if [[ "$NODE_VER" == v22.* ]]; then
    pass "Node.js version is v22.x ($NODE_VER)"
else
    fail "Node.js version expected v22.x, got $NODE_VER"
fi

# ---------------------------------------------------------------------------
# 2. Directories
# ---------------------------------------------------------------------------
section "2. Directories"

REQUIRED_DIRS=(
    "${OPENCLAW_HOME}/agents"
    "${OPENCLAW_HOME}/completions"
    "${OPENCLAW_HOME}/credentials"
    "${OPENCLAW_HOME}/logs"
    "${HOME}/.config/systemd/user"
    "${WORKSPACE}/data/taskcore"
    "${WORKSPACE}/data/task-dashboard"
    "${WORKSPACE}/data/incidents"
    "${WORKSPACE}/logs"
    "${WORKSPACE}/credentials"
    "${WORKSPACE}/.venv"
    "${WORKSPACE}/core"
)

for dir in "${REQUIRED_DIRS[@]}"; do
    if [ -d "$dir" ]; then
        pass "$dir"
    else
        fail "$dir missing"
    fi
done

# ---------------------------------------------------------------------------
# 3. git-crypt
# ---------------------------------------------------------------------------
section "3. git-crypt"

SECRETS_FILE="${WORKSPACE}/infra/secrets/env/secrets.env"

if [ -f "${SECRETS_FILE}" ]; then
    FILE_TYPE=$(file "${SECRETS_FILE}")
    if echo "${FILE_TYPE}" | grep -qE "ASCII|UTF-8|text"; then
        pass "secrets.env is decrypted (${FILE_TYPE##*: })"
    else
        fail "secrets.env appears encrypted (${FILE_TYPE##*: })"
    fi
else
    fail "secrets.env not found"
fi

# ---------------------------------------------------------------------------
# 4. Key files
# ---------------------------------------------------------------------------
section "4. Key files"

KEY_FILES=(
    "${OPENCLAW_HOME}/openclaw.json:Gateway config"
    "${WORKSPACE}/infra/secrets/env/secrets.env:Secrets env"
    "${WORKSPACE}/infra/secrets/env/taskcore.env:Taskcore env"
    "${WORKSPACE}/credentials/dashboard-users.json:Dashboard credentials"
    "${WORKSPACE}/credentials/telegram-allowFrom.json:Telegram allowlist"
    "${WORKSPACE}/infra/infrastructure-manifest.yaml:Infrastructure manifest"
)

for entry in "${KEY_FILES[@]}"; do
    path="${entry%%:*}"
    label="${entry##*:}"
    if [ -f "$path" ]; then
        pass "$label ($path)"
    else
        fail "$label ($path) missing"
    fi
done

# events.jsonl — may be owned by taskcore, check with sudo
if sudo test -f "${WORKSPACE}/data/taskcore/events.jsonl" 2>/dev/null; then
    pass "events.jsonl exists"
else
    fail "events.jsonl missing (${WORKSPACE}/data/taskcore/events.jsonl)"
fi

# ---------------------------------------------------------------------------
# 5. User services
# ---------------------------------------------------------------------------
section "5. User services"

# Use process substitution (not pipe) so pass/fail update parent counters
while IFS='|' read -r name expected; do
    unit="$name"
    active=$(get_active --user)
    enabled=$(get_enabled --user)

    case "$expected" in
        enabled)
            if [ "$active" = "active" ] && [[ "$enabled" == enabled* ]]; then
                pass "$name (active, enabled)"
            elif [[ "$enabled" == enabled* ]]; then
                warn "$name enabled but $active"
            else
                fail "$name expected enabled, got active=$active enabled=$enabled"
            fi
            ;;
        dead)
            # Dead = inactive, failed, disabled, masked, or not-found
            if [[ "$active" =~ ^(inactive|failed)$ ]] || [[ "$enabled" =~ ^(not-found|disabled|masked)$ ]]; then
                pass "$name (dead as expected)"
            else
                fail "$name expected dead, got active=$active enabled=$enabled"
            fi
            ;;
        static)
            if [ "$enabled" = "static" ] || [ -f "${HOME}/.config/systemd/user/${name}" ] || [ -L "${HOME}/.config/systemd/user/${name}" ]; then
                pass "$name (static unit present)"
            else
                fail "$name expected static, unit not found"
            fi
            ;;
    esac
done < <(manifest_entries systemd_user_services)

# ---------------------------------------------------------------------------
# 6. User timers
# ---------------------------------------------------------------------------
section "6. User timers"

while IFS='|' read -r name expected; do
    unit="$name"
    active=$(get_active --user)
    enabled=$(get_enabled --user)

    if [ "$expected" = "enabled" ]; then
        if [ "$active" = "active" ] && [[ "$enabled" == enabled* ]]; then
            pass "$name (active, enabled)"
        elif [[ "$enabled" == enabled* ]]; then
            warn "$name enabled but $active"
        else
            fail "$name expected enabled, got active=$active enabled=$enabled"
        fi
    fi
done < <(manifest_entries systemd_user_timers)

# ---------------------------------------------------------------------------
# 7. System services
# ---------------------------------------------------------------------------
section "7. System services"

while IFS='|' read -r name expected; do
    unit="$name"
    active=$(get_active)
    enabled=$(get_enabled)

    case "$expected" in
        enabled)
            if [ "$active" = "active" ] && [[ "$enabled" == enabled* ]]; then
                pass "$name (active, enabled)"
            elif [[ "$enabled" == enabled* ]]; then
                warn "$name enabled but $active"
            else
                fail "$name expected enabled, got active=$active enabled=$enabled"
            fi
            ;;
        dead)
            if [[ "$active" =~ ^(inactive|failed)$ ]] || [[ "$enabled" =~ ^(not-found|disabled|masked)$ ]]; then
                pass "$name (dead as expected)"
            else
                fail "$name expected dead, got active=$active enabled=$enabled"
            fi
            ;;
    esac
done < <(manifest_entries systemd_system_services)

# ---------------------------------------------------------------------------
# 8. Crontab
# ---------------------------------------------------------------------------
section "8. Crontab"

CURRENT_CRON=$(crontab -l 2>/dev/null || true)

while read -r fragment; do
    if echo "${CURRENT_CRON}" | grep -qF "${fragment}"; then
        pass "cron: ${fragment}"
    else
        fail "cron: ${fragment} not found in crontab"
    fi
done < <("${VENV_PYTHON}" -c "
import yaml
with open('${MANIFEST}') as f:
    m = yaml.safe_load(f)
for c in m.get('cron_user', []):
    print(c['command_contains'])
")

# Root crontab should be empty
ROOT_CRON=$(sudo crontab -l 2>/dev/null || true)
if [ -z "${ROOT_CRON}" ] || echo "${ROOT_CRON}" | grep -q "^no crontab"; then
    pass "root crontab is empty"
else
    fail "root crontab is not empty (should be empty per manifest)"
fi

# ---------------------------------------------------------------------------
# 9. Health endpoints
# ---------------------------------------------------------------------------
section "9. Health endpoints"

check_endpoint() {
    local url="$1"
    local label="$2"
    local code
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$url" 2>/dev/null) || code="000"
    if [ "$code" -ge 200 ] && [ "$code" -lt 400 ]; then
        pass "$label ($url) HTTP $code"
    else
        fail "$label ($url) HTTP $code"
    fi
}

check_endpoint "http://127.0.0.1:18800/health" "Taskcore daemon"
check_endpoint "http://127.0.0.1:3100" "Auth gate"
check_endpoint "http://127.0.0.1:18801/health" "Dashboard API"

# ---------------------------------------------------------------------------
# 10. Permissions
# ---------------------------------------------------------------------------
section "10. Permissions"

# events.jsonl owned by taskcore
EVENTS_OWNER=$(sudo stat -c '%U' "${WORKSPACE}/data/taskcore/events.jsonl" 2>/dev/null) || EVENTS_OWNER="unknown"
if [ "$EVENTS_OWNER" = "taskcore" ]; then
    pass "events.jsonl owned by taskcore"
else
    fail "events.jsonl owned by ${EVENTS_OWNER} (expected taskcore)"
fi

# events.jsonl append-only
if sudo lsattr "${WORKSPACE}/data/taskcore/events.jsonl" 2>/dev/null | grep -q 'a'; then
    pass "events.jsonl has append-only flag"
else
    fail "events.jsonl missing append-only flag"
fi

# taskcore.env mode 600
TASKCORE_ENV="${WORKSPACE}/infra/secrets/env/taskcore.env"
if [ -f "${TASKCORE_ENV}" ]; then
    MODE=$(sudo stat -c '%a' "${TASKCORE_ENV}" 2>/dev/null) || MODE="???"
    if [ "$MODE" = "600" ]; then
        pass "taskcore.env mode 600"
    else
        warn "taskcore.env mode $MODE (expected 600)"
    fi
fi

# Caddy must be able to read the built SPA files or ops.futarchy.ai returns 403
# after auth succeeds.
DASHBOARD_DIST="${WORKSPACE}/apps/dashboard/dist/index.html"
if sudo -n -u caddy test -r "${DASHBOARD_DIST}" 2>/dev/null; then
    pass "caddy can read dashboard dist (${DASHBOARD_DIST})"
else
    fail "caddy cannot read dashboard dist (${DASHBOARD_DIST})"
fi

# loginctl linger
if loginctl show-user ubuntu 2>/dev/null | grep -q "Linger=yes"; then
    pass "loginctl linger enabled for ubuntu"
else
    fail "loginctl linger not enabled for ubuntu"
fi

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
echo ""
echo -e "${BOLD}===== Results =====${NC}"
echo -e "  ${GREEN}PASS: ${PASS_COUNT}${NC}"
echo -e "  ${RED}FAIL: ${FAIL_COUNT}${NC}"
echo -e "  ${YELLOW}WARN: ${WARN_COUNT}${NC}"
echo ""

if [ "${FAIL_COUNT}" -gt 0 ]; then
    echo -e "${RED}${BOLD}VALIDATION FAILED${NC} (${FAIL_COUNT} failures)"
    exit 1
else
    echo -e "${GREEN}${BOLD}ALL CHECKS PASSED${NC}"
    exit 0
fi

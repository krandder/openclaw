#!/usr/bin/env bash
# setup-taskcore-user.sh — Create the taskcore system user and configure
# filesystem isolation for the taskcore daemon.
#
# Requires: sudo
#
# This script is idempotent (safe to re-run). It will:
#   1. Install ACL tools
#   2. Create the 'openclaw' group and 'taskcore' system user
#   3. Set POSIX ACLs so taskcore can access the workspace
#   4. Transfer ownership of taskcore data files (event log, state, incidents)
#   5. Install the system-level systemd service
#   6. Print a summary of what was done
#
# Usage:
#   sudo bash infra/host/setup-taskcore-user.sh
#
# After running:
#   sudo systemctl start taskcore-daemon.service

set -euo pipefail

# --- Paths ---
WORKSPACE="/home/ubuntu/.openclaw/workspace"
OPENCLAW_HOME="/home/ubuntu/.openclaw"
UNIT_SRC="${WORKSPACE}/infra/host/systemd/taskcore-daemon.service"
UNIT_DST="/etc/systemd/system/taskcore-daemon.service"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

ok()   { echo -e "${GREEN}[OK]${NC}   $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
fail() { echo -e "${RED}[FAIL]${NC} $1"; }
step() { echo -e "\n--- $1 ---"; }

# --- Require root ---
if [ "$(id -u)" -ne 0 ]; then
    fail "This script must be run with sudo"
    exit 1
fi

echo "=== Taskcore System User Setup ==="
echo "Workspace: ${WORKSPACE}"
echo ""

# --- Step 1: Install ACL tools ---
step "Installing ACL tools"
if dpkg -s acl &>/dev/null; then
    ok "acl package already installed"
else
    apt-get install -y acl >/dev/null 2>&1
    ok "acl package installed"
fi

# --- Step 2: Create group and user ---
step "Creating openclaw group and taskcore user"

if getent group openclaw >/dev/null 2>&1; then
    ok "Group 'openclaw' already exists"
else
    groupadd openclaw
    ok "Group 'openclaw' created"
fi

if getent passwd taskcore >/dev/null 2>&1; then
    ok "User 'taskcore' already exists"
else
    useradd --system --no-create-home --shell /usr/sbin/nologin \
        --gid openclaw taskcore
    ok "User 'taskcore' created (system, no home, gid=openclaw)"
fi

# Add ubuntu to openclaw group (for reading taskcore-owned files)
if id ubuntu 2>/dev/null | grep -q openclaw; then
    ok "ubuntu already in openclaw group"
else
    usermod -aG openclaw ubuntu
    ok "ubuntu added to openclaw group"
fi

# Add taskcore to ubuntu group (for reading ubuntu-owned workspace files)
if id taskcore 2>/dev/null | grep -q '(ubuntu)'; then
    ok "taskcore already in ubuntu group"
else
    usermod -aG ubuntu taskcore
    ok "taskcore added to ubuntu group"
fi

echo ""
echo "  taskcore: $(id taskcore)"
echo "  ubuntu:   $(id ubuntu | grep -o 'groups=.*')"

# --- Step 3: Set up ACLs ---
step "Configuring POSIX ACLs"

# Traverse permissions on parent directories
setfacl -m u:taskcore:x /home/ubuntu
ok "Traverse (x) on /home/ubuntu"

setfacl -m u:taskcore:rx "${OPENCLAW_HOME}"
ok "Read+traverse (rx) on ${OPENCLAW_HOME}"

# Recursive rwX on workspace (X = execute only on directories)
setfacl -R -m u:taskcore:rwX "${WORKSPACE}" 2>/dev/null || true
setfacl -R -d -m u:taskcore:rwX "${WORKSPACE}" 2>/dev/null || true
ok "Recursive rwX + default ACLs for taskcore on workspace"

# Agent configs and sessions
if [ -d "${OPENCLAW_HOME}/agents" ]; then
    setfacl -R -m u:taskcore:rwX "${OPENCLAW_HOME}/agents" 2>/dev/null || true
    setfacl -R -d -m u:taskcore:rwX "${OPENCLAW_HOME}/agents" 2>/dev/null || true
    ok "rwX on agents dir"
fi

# OpenClaw config (read-only)
if [ -f "${OPENCLAW_HOME}/openclaw.json" ]; then
    setfacl -m u:taskcore:r "${OPENCLAW_HOME}/openclaw.json"
    ok "Read-only on openclaw.json"
fi

# Credentials (read-only)
if [ -d "${WORKSPACE}/credentials" ]; then
    setfacl -R -m u:taskcore:rX "${WORKSPACE}/credentials" 2>/dev/null || true
    ok "Read-only on credentials/"
fi

# Ensure ubuntu retains access to files created by taskcore
setfacl -R -d -m u:ubuntu:rwX "${WORKSPACE}" 2>/dev/null || true
ok "Default ACLs: ubuntu retains rwX on new files"

# --- Step 4: Transfer ownership of taskcore data files ---
step "Transferring ownership of data files"

# Event log directory — exclusive to taskcore
TASKCORE_DATA="${WORKSPACE}/data/taskcore"
if [ -d "${TASKCORE_DATA}" ]; then
    # Create events.jsonl if it doesn't exist (fresh install)
    touch "${TASKCORE_DATA}/events.jsonl"

    # Remove append-only before chown (may or may not be set)
    chattr -a "${TASKCORE_DATA}/events.jsonl" 2>/dev/null || true

    chown -R taskcore:openclaw "${TASKCORE_DATA}/"
    chmod 700 "${TASKCORE_DATA}/"
    chmod 600 "${TASKCORE_DATA}/events.jsonl"

    # Snapshots directory
    mkdir -p "${TASKCORE_DATA}/snapshots"
    chown -R taskcore:openclaw "${TASKCORE_DATA}/snapshots/"
    chmod 700 "${TASKCORE_DATA}/snapshots/"

    # Restore append-only on event log
    chattr +a "${TASKCORE_DATA}/events.jsonl"
    ok "Event log: taskcore:openclaw, mode 600, append-only"
else
    warn "Taskcore data dir not found: ${TASKCORE_DATA}"
fi

# Lock file
touch "${WORKSPACE}/data/taskcore.lock"
chown taskcore:openclaw "${WORKSPACE}/data/taskcore.lock"
ok "Lock file: taskcore:openclaw"

# State export files — daemon writes, dashboard reads
DASH_DATA="${WORKSPACE}/data/task-dashboard"
for f in state.json task_run_lifecycle.jsonl executor_runtime.json; do
    touch "${DASH_DATA}/${f}"
    chown taskcore:openclaw "${DASH_DATA}/${f}"
    chmod 640 "${DASH_DATA}/${f}"
done
ok "State export files: taskcore:openclaw, mode 640"

# Incidents directory — daemon appends, cron reads
if [ -d "${WORKSPACE}/data/incidents" ]; then
    chown -R taskcore:openclaw "${WORKSPACE}/data/incidents/"
    chmod -R g+r "${WORKSPACE}/data/incidents/"
    ok "Incidents dir: taskcore:openclaw, group-readable"
fi

# Log file
mkdir -p "${WORKSPACE}/logs"
touch "${WORKSPACE}/logs/taskcore-daemon.log"
chown taskcore:openclaw "${WORKSPACE}/logs/taskcore-daemon.log"
chmod 640 "${WORKSPACE}/logs/taskcore-daemon.log"
ok "Log file: taskcore:openclaw, mode 640"

# Secrets env file
ENV_FILE="${WORKSPACE}/infra/secrets/env/taskcore.env"
if [ -f "${ENV_FILE}" ]; then
    chown taskcore:openclaw "${ENV_FILE}"
    chmod 600 "${ENV_FILE}"
    ok "taskcore.env: taskcore:openclaw, mode 600"
else
    warn "taskcore.env not found at ${ENV_FILE}"
fi

# --- Step 5: Install systemd service ---
step "Installing system-level systemd service"

if [ ! -f "${UNIT_SRC}" ]; then
    fail "Unit file not found: ${UNIT_SRC}"
    exit 1
fi

cp "${UNIT_SRC}" "${UNIT_DST}"
ok "Copied unit to ${UNIT_DST}"

systemctl daemon-reload
ok "systemd daemon reloaded"

systemctl enable taskcore-daemon.service
ok "taskcore-daemon.service enabled (starts at boot)"

# --- Step 6: Disable old user service if present ---
OLD_USER_UNIT="/home/ubuntu/.config/systemd/user/taskcore-daemon.service"
if [ -f "${OLD_USER_UNIT}" ] || [ -L "${OLD_USER_UNIT}" ]; then
    # Run as ubuntu user to manage user-level systemd
    su - ubuntu -c "systemctl --user disable taskcore-daemon.service 2>/dev/null" || true
    ok "Old user-level service disabled"
else
    ok "No old user-level service found"
fi

# --- Summary ---
echo ""
echo "=== Setup Complete ==="
echo ""
echo "To start the daemon:"
echo "  sudo systemctl start taskcore-daemon.service"
echo ""
echo "To verify:"
echo "  sudo systemctl status taskcore-daemon.service"
echo "  curl -s localhost:18800/health"
echo "  ps -eo user,pid,cmd | grep daemon.ts"
echo ""
echo "The daemon runs as 'taskcore' user. Event log is isolated:"
echo "  only the daemon can write to data/taskcore/events.jsonl"

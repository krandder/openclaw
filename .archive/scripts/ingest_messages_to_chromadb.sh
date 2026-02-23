#!/usr/bin/env bash
set -euo pipefail

# Expected optional sources (exported message archives)
WHATSAPP_DIR="${WHATSAPP_DIR:-$HOME/chat-exports/whatsapp}"
IMESSAGE_DIR="${IMESSAGE_DIR:-$HOME/chat-exports/imessage}"
STAGING_DIR="/home/ubuntu/.openclaw/workspace/shared-memory/messages"
mkdir -p "$STAGING_DIR"

copy_md () {
  local src="$1"
  if [[ -d "$src" ]]; then
    find "$src" -type f \( -name "*.md" -o -name "*.txt" \) -print0 | while IFS= read -r -d '' f; do
      bn=$(basename "$f")
      cp "$f" "$STAGING_DIR/$bn"
    done
  fi
}

copy_md "$WHATSAPP_DIR"
copy_md "$IMESSAGE_DIR"

/home/ubuntu/.openclaw/workspace/scripts/sync_chromadb.sh

echo "Ingest complete from: $WHATSAPP_DIR and $IMESSAGE_DIR"

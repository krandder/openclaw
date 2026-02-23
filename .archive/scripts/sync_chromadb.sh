#!/usr/bin/env bash
set -euo pipefail
cd /home/ubuntu/.openclaw/workspace
/home/ubuntu/.openclaw/workspace/.venv_memory/bin/python scripts/sync_chromadb.py

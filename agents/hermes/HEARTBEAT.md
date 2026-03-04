# HEARTBEAT.md

# Keep this file empty (or with only comments) to skip heartbeat API calls.

# Add tasks below when you want the agent to check something periodically.

## Triage: check fleet status
- Query taskcore health: `curl -s http://127.0.0.1:18800/health`
- If there are exhausted or blocked tasks that need attention, summarize for Kas via Telegram DM.


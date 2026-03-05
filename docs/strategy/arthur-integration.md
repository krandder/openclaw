# Arthur Lima — Integration Plan

> How to bring Arthur into the AI-agent-assisted workflow.
> Last updated: 2026-02-27

## Arthur's Current Setup

- Uses **VSCode with Antigravity** (Google's agent-first IDE fork of VSCode)
- Has access to **Claude Opus 4.6** (through Antigravity's model selector)
- Works on: api.futarchy.fi, Checkpoint indexers, charts, subgraphs
- Communicates in Portuguese, based in same city as Kelvin
- Telegram: @ArthurLima16

## Antigravity

Google's agent-first IDE. Fork of VS Code with "Mission Control" for managing multiple autonomous AI agents in parallel. Uses Open VSX Registry. Supports Gemini 3 primary + Claude as option. Can dispatch 5+ agents simultaneously.

Complements Claude Code CLI well:
- Antigravity: visual feedback, frontend/chart work, multi-agent parallel dispatch
- Claude Code CLI: infrastructure, backend, server-side automation, headless mode

## Integration Tiers

### Tier 1: Quick Wins (this week)

1. **Shared `CLAUDE.md`** in futarchy repos (via Git) — project conventions, architecture notes
2. **Claude Code GitHub Actions** (`@claude` in PRs) — install via `/install-github-app`
3. **Add Arthur to Tailscale** — VPN access to colony server (100.71.71.17)

### Tier 2: Medium Effort (1-2 weeks)

4. **Unix user on colony server** — `sudo adduser arthur`, SSH via Tailscale
5. **Arthur in Telegram directory** — add to allowlist + pairing
6. **Expose taskcore API on Tailscale** — bind to 100.71.71.17:18800 instead of localhost
7. **Claude for Teams** ($30/seat/month) — shared billing for Claude Code

### Tier 3: Full Integration (2-4 weeks)

8. **"human-arthur" agent role** in taskcore registry — orchestration assigns tasks to Arthur
9. **Task dashboard access** — via Tailscale at 100.71.71.17:3000
10. **CLI wrapper/MCP server** for Arthur to manage tasks from his local env
11. **Branch strategy** — `arthur/*` branches, `agent/*` branches, PRs for merging

## Key Facts

- Claude Code sessions are NOT shareable between users
- Collaboration happens through: shared Git repos, shared CLAUDE.md, shared taskcore
- Tailscale IPs: colony=100.71.71.17, Kelvin Mac=100.75.231.18
- Taskcore API: localhost:18800 (JSONL persistence, default backend)
- Agent registry: agents/registry.json

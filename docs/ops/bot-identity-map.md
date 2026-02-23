# Bot Identity Map

Quick reference for the three Claude assistants in this workspace.

```
┌─────────────────────────────────────────────────────────────────┐
│                         Kas's Assistant Team                     │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────┐  ┌─────────────────────┐  ┌─────────────────────┐
│      CODEX          │  │      HERMES         │  │   @kasclaudebot     │
│   (Main Brain)      │  │   (Specialized)     │  │   (Fallback)        │
├─────────────────────┤  ├─────────────────────┤  ├─────────────────────┤
│ Interface:          │  │ Interface:          │  │ Interface:          │
│  • OpenClaw CLI     │  │  • TBD              │  │  • Telegram only    │
│  • Gateway          │  │                     │  │                     │
│  • Primary access   │  │                     │  │                     │
│                     │  │                     │  │                     │
│ Memory:             │  │ Memory:             │  │ Memory:             │
│  • MEMORY.md        │  │  • TBD              │  │  • None (stateless) │
│  • Daily notes      │  │                     │  │                     │
│  • Full context     │  │                     │  │                     │
│                     │  │                     │  │                     │
│ Capabilities:       │  │ Capabilities:       │  │ Capabilities:       │
│  • Automation       │  │  • TBD by Kas       │  │  • Direct API calls │
│  • Git ops          │  │                     │  │  • Quick queries    │
│  • Long tasks       │  │                     │  │  • Emergency access │
│  • Heartbeats       │  │                     │  │  • Troubleshooting  │
│  • Proactive work   │  │                     │  │                     │
│                     │  │                     │  │                     │
│ Identity:           │  │ Identity:           │  │ Identity:           │
│  • SOUL.md          │  │  • Separate SOUL    │  │  • SOUL_KASCLAUDEBOT│
│  • USER.md          │  │    (to be created)  │  │  • USER_KASCLAUDEBOT│
│                     │  │                     │  │                     │
│ Config:             │  │ Config:             │  │ Config:             │
│  • .env.codex       │  │  • TBD              │  │  • .env.claudebot   │
│                     │  │                     │  │                     │
│ Use when:           │  │ Use when:           │  │ Use when:           │
│  • Complex tasks    │  │  • TBD              │  │  • Gateway is down  │
│  • Need context     │  │                     │  │  • Need quick answer│
│  • Automation       │  │                     │  │  • SSH unstable     │
│  • Main work        │  │                     │  │  • Simple queries   │
└─────────────────────┘  └─────────────────────┘  └─────────────────────┘
```

## Key Principles

**🎭 Separate Identities**
Each bot has its own SOUL and USER files. No sharing, no confusion.

**🔐 Separate Credentials**
Each bot uses dedicated `.env` files with isolated API keys and tokens.

**🎯 Clear Roles**
- **Codex**: The main worker - deep, capable, proactive
- **Hermes**: Specialized function (TBD)
- **@kasclaudebot**: The backup - simple, reliable, always available

**🤝 Complementary, Not Competitive**
They work together as a team, each covering different needs.

**💾 Memory Isolation**
- Codex has full memory systems
- Hermes TBD
- @kasclaudebot is deliberately stateless

**📝 Shared Daily Logs**
`memory/YYYY-MM-DD.md` captures events from all contexts for continuity.

## Files to Read

When you wake up as...

**Codex:**
1. SOUL.md
2. USER.md
3. MEMORY.md (if main session)
4. memory/YYYY-MM-DD.md (today + yesterday)

**Hermes:**
- TBD by Kas

**@kasclaudebot:**
1. SOUL_KASCLAUDEBOT.md
2. USER_KASCLAUDEBOT.md
3. (No memory system - stateless by design)

## Current Status

✅ **Codex**: Fully operational, identity established
❓ **Hermes**: Mentioned but not yet defined
✅ **@kasclaudebot**: Identity established, running as PID 20897

---

**Last updated:** 2026-02-13 by @kasclaudebot

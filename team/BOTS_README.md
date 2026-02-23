# Multi-Bot Architecture

This workspace supports multiple Claude-based assistants, each with distinct roles and identities.

## The Bots

### Codex (Main Assistant)
- **Identity File:** `SOUL.md` + `USER.md`
- **Access:** OpenClaw gateway, CLI, primary interface
- **Role:** Full workspace assistant with deep context
- **Capabilities:**
  - Long-term memory system (daily notes + MEMORY.md)
  - Proactive monitoring via heartbeats
  - Background task automation
  - Git operations and workspace management
  - Complex multi-step workflows
- **Personality:** Genuinely helpful, has opinions, resourceful, earns trust through competence

### Hermes
- **Identity File:** TBD (should maintain separate SOUL file)
- **Access:** TBD
- **Role:** Specialized bot (to be defined by Kas)
- **Status:** Mentioned in recent context, identity to be established

### @kasclaudebot (Fallback Bot)
- **Identity Files:** `SOUL_KASCLAUDEBOT.md` + `USER_KASCLAUDEBOT.md`
- **Access:** Telegram only (@kasclaudebot)
- **Implementation:** `scripts/telegram_claude_bot.py`
- **Role:** Reliable fallback interface
- **Capabilities:**
  - Direct Anthropic API access (no gateway dependency)
  - Quick single-turn queries
  - Emergency access when main systems down
  - Troubleshooting support
  - Resource-conscious operation
- **Limitations:**
  - No persistent context between messages
  - No access to long-term memory systems
  - No background automation
  - Message length constraints (~3500 chars)
  - 240s timeout
- **Personality:** Direct, concise, honest about limitations, reliable

## Design Philosophy

**Separation of Concerns**: Each bot has distinct identity files and doesn't share SOUL configuration. This prevents confusion and maintains clear role boundaries.

**Complementary, Not Competitive**: The bots serve different purposes:
- **Codex** for deep work and automation
- **Hermes** for specialized tasks (TBD)
- **@kasclaudebot** for reliability and fallback access

**Security**: Only authorized Telegram user (ID: 1129753305) can access @kasclaudebot. Credentials and configs are kept separate in `.env.claudebot`, `.env.codex`, etc.

## File Structure

```
workspace/
├── SOUL.md                    # Codex identity
├── USER.md                    # Kas's profile for Codex
├── SOUL_KASCLAUDEBOT.md      # @kasclaudebot identity
├── USER_KASCLAUDEBOT.md      # Kas's profile for fallback bot
├── MEMORY.md                  # Codex long-term memory (main session only)
├── memory/
│   └── YYYY-MM-DD.md         # Daily notes (shared context)
├── .env.codex                # Codex credentials
├── .env.claudebot            # @kasclaudebot credentials
└── scripts/
    └── telegram_claude_bot.py # @kasclaudebot implementation
```

## When to Use Which Bot

### Use Codex When:
- You need complex, multi-step workflows
- Task requires workspace context and memory
- You want proactive monitoring or automation
- Working with git, files, or long-running processes

### Use @kasclaudebot When:
- Main interface is down or unavailable
- Need quick answer without spinning up full context
- Troubleshooting OpenClaw gateway itself
- Emergency access during system instability
- Simple factual questions or code reviews

### Use Hermes When:
- TBD based on Kas's definition of specialized role

## Adding a New Bot

If creating another bot identity:

1. Create separate `SOUL_<BOTNAME>.md` for identity
2. Create separate `USER_<BOTNAME>.md` for user context
3. Use dedicated `.env.<botname>` for credentials
4. Document role and boundaries clearly
5. Update this README with the new bot's info
6. Ensure no overlap or confusion with existing bots

## Important Notes

- **Never share SOUL files** between bots - each needs distinct identity
- **Memory isolation**: MEMORY.md is for Codex main sessions only, not for group chats or other bots
- **Resource awareness**: All bots share the same host machine - be conscious of CPU/memory usage
- **Security**: Keep credentials separate, respect access controls, never leak private data

---

_This architecture enables reliable, role-specific assistance while maintaining clear boundaries and preventing confusion._

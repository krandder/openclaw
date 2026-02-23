#!/usr/bin/env python3
import asyncio
import os
import shlex
import subprocess
from datetime import datetime, timezone

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

WORKDIR = "/home/ubuntu/.openclaw/workspace"
LOG_PATH = os.path.join(WORKDIR, "logs", "codex_telegram_bot.log")


def log(line: str) -> None:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds") + "Z"
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"{ts} {line}\n")


def ctx(update: Update) -> str:
    uid = update.effective_user.id if update.effective_user else None
    chat_id = update.effective_chat.id if update.effective_chat else None
    chat_type = update.effective_chat.type if update.effective_chat else None
    mid = update.message.message_id if update.message else None
    return f"uid={uid} chat={chat_id} type={chat_type} mid={mid}"


def allow_only(update: Update) -> bool:
    """Authorization + anti-loop guard.

    - Always deny bot users (prevents bot-to-bot loops).
    - If ALLOW_TELEGRAM_USER_ID is unset: fail-closed in groups/supergroups.
      (Fail-open in DMs is acceptable for initial bootstrap.)
    """
    if update.effective_user and getattr(update.effective_user, "is_bot", False):
        return False

    allow_id = os.getenv("ALLOW_TELEGRAM_USER_ID", "").strip()
    if not allow_id:
        if update.effective_chat and update.effective_chat.type in ("group", "supergroup"):
            return False
        return True

    uid = update.effective_user.id if update.effective_user else None
    return str(uid) == allow_id


async def reject(update: Update, reason: str) -> None:
    if update.message:
        log(f"DENY {reason} {ctx(update)}")
        await update.message.reply_text(f"DENIED: {reason}")


def run_cmd(cmd: list[str], timeout_s: int = 120) -> tuple[int, str, str]:
    p = subprocess.run(
        cmd,
        cwd=WORKDIR,
        text=True,
        capture_output=True,
        timeout=timeout_s,
        env=os.environ.copy(),
    )
    return p.returncode, p.stdout.strip(), p.stderr.strip()


async def health(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allow_only(update):
        await reject(update, "not allowlisted")
        return
    log(f"health {ctx(update)}")
    # Prefer openclaw CLI, but fall back to systemd status if openclaw isn't available.
    cmd = ""
    cmd += "(command -v /home/ubuntu/.npm-global/bin/openclaw >/dev/null 2>&1 && /home/ubuntu/.npm-global/bin/openclaw status && /home/ubuntu/.npm-global/bin/openclaw gateway status)"
    cmd += " || (echo 'openclaw_cli_unavailable_or_failed'; systemctl --user --no-pager status openclaw-gateway.service 2>/dev/null || true)"
    rc, out, err = run_cmd(["bash", "-lc", cmd], timeout_s=60)
    text = out if out else err if err else f"ok (rc={rc})"
    await update.message.reply_text(text[:3500])


async def _codex_run(update: Update, prompt: str) -> None:
    log(f"codex prompt_len={len(prompt)} {ctx(update)}")

    cmd = ["bash", os.path.join(WORKDIR, "scripts", "codex_telegram_fallback.sh"), prompt]
    try:
        rc, out, err = run_cmd(cmd, timeout_s=int(os.getenv("CODEX_TIMEOUT_S", "180")))
    except subprocess.TimeoutExpired:
        log(f"codex timeout {ctx(update)}")
        await update.message.reply_text("ERROR: codex timeout")
        return

    log(f"codex rc={rc} out_len={len(out)} err_len={len(err)} {ctx(update)}")

    if out:
        await update.message.reply_text(out[:3500])
    else:
        await update.message.reply_text((err or f"ERROR: rc={rc}")[:3500])


async def codex_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allow_only(update):
        await reject(update, "not allowlisted")
        return
    if not context.args:
        await update.message.reply_text("Usage: /codex <prompt> (or just send text without a command)")
        return

    prompt = " ".join(context.args)
    await _codex_run(update, prompt)


async def codex_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Treat plain text as a Codex prompt, but ONLY in DMs.

    In groups, ignore plain text to prevent bot-to-bot loops / noise. Use /codex in groups.
    """
    if not allow_only(update):
        await reject(update, "not allowlisted")
        return

    if not update.effective_chat or update.effective_chat.type in ("group", "supergroup"):
        # Silence in groups is intentional; still log receipt to support validation.
        log(f"IGNORE_GROUP_TEXT {ctx(update)}")
        return

    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    if text.startswith("/"):
        return

    await _codex_run(update, text)


async def claude_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allow_only(update):
        await reject(update, "not allowlisted")
        return
    if not context.args:
        await update.message.reply_text("Usage: /claude <prompt>")
        return

    prompt = " ".join(context.args)
    log(f"claude prompt_len={len(prompt)} {ctx(update)}")

    cmd = ["bash", os.path.join(WORKDIR, "scripts", "claude_telegram_fallback.sh"), prompt]
    try:
        rc, out, err = run_cmd(cmd, timeout_s=int(os.getenv("CLAUDE_TIMEOUT_S", "240")))
    except subprocess.TimeoutExpired:
        log(f"claude timeout {ctx(update)}")
        await update.message.reply_text("ERROR: claude timeout")
        return

    log(f"claude rc={rc} out_len={len(out)} err_len={len(err)} {ctx(update)}")

    if out:
        await update.message.reply_text(out[:3500])
    else:
        await update.message.reply_text((err or f"ERROR: rc={rc}")[:3500])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not allow_only(update):
        await reject(update, "not allowlisted")
        return
    await update.message.reply_text(
        "Ops bot ready (Codex + Claude).\n\n"
        "Commands:\n"
        "/health\n"
        "/codex <prompt>\n"
        "/claude <prompt>\n\n"
        "Tip: you can also just send a normal message (no /codex) and I'll treat it as a Codex prompt."
    )


def main() -> None:
    token = os.getenv("TG_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("Missing TG_BOT_TOKEN")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("health", health))
    app.add_handler(CommandHandler("codex", codex_cmd))
    app.add_handler(CommandHandler("claude", claude_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, codex_text))

    log("bot_start")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

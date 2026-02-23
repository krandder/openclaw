#!/usr/bin/env python3
"""Classifier for announce delivery errors.

Goal: prevent retry storms for deterministic, non-retryable configuration errors.
"""

from __future__ import annotations

import re
from typing import Any

_NON_RETRYABLE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "missing_target",
        re.compile(r"\b(missing|required).*(chat.?id|target|to)\b|\bchat.?id.*(missing|required)\b", re.I),
    ),
    (
        "invalid_target",
        re.compile(
            r"\b(chat not found|peer_id_invalid|invalid chat(?:_id)?|invalid peer|user not found|channel invalid)\b",
            re.I,
        ),
    ),
    (
        "forbidden_target",
        re.compile(r"\b(bot was kicked|chat_write_forbidden|forbidden: bot was blocked|not enough rights)\b", re.I),
    ),
    (
        "delivery_contract_violation",
        re.compile(r"delivery\.mode\s*=\s*none.*(forbid|forbids|invalid|target fields)", re.I),
    ),
]


def _extract_message(err: Any) -> str:
    if err is None:
        return ""
    if isinstance(err, str):
        return err
    parts: list[str] = []
    for key in ("message", "error", "reason", "code"):
        try:
            v = err.get(key) if isinstance(err, dict) else getattr(err, key, None)
        except Exception:
            v = None
        if v not in (None, ""):
            parts.append(str(v))
    if not parts:
        parts.append(str(err))
    return " | ".join(parts)


def classify_announce_error(err: Any) -> dict[str, Any]:
    msg = _extract_message(err)
    lowered = msg.lower()
    for reason, pattern in _NON_RETRYABLE_PATTERNS:
        if pattern.search(lowered):
            return {
                "retryable": False,
                "reason": reason,
                "message": msg,
            }
    return {
        "retryable": True,
        "reason": "transient_or_unknown",
        "message": msg,
    }


def should_retry_announce_error(err: Any) -> bool:
    return bool(classify_announce_error(err)["retryable"])


__all__ = ["classify_announce_error", "should_retry_announce_error"]

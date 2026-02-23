#!/usr/bin/env python3
"""Announce delivery retry policy.

Integrates non-retryable classifier into queue retry decisions so deterministic
config errors are marked permanent and not re-enqueued.
"""

from __future__ import annotations

from typing import Any

from scripts.announce_delivery_classifier import classify_announce_error


def decide_announce_retry(err: Any, *, attempt: int, max_attempts: int = 3) -> dict[str, Any]:
    """Return retry/permanent-failure decision for an announce delivery error."""
    c = classify_announce_error(err)
    if not c["retryable"]:
        reason = str(c["reason"])
        return {
            "retry": False,
            "terminal": True,
            "reason": reason,
            "metricKey": f"announce_permanent_failure.{reason}",
            "message": c["message"],
            "attempt": int(attempt),
            "maxAttempts": int(max_attempts),
        }

    if int(attempt) >= int(max_attempts):
        return {
            "retry": False,
            "terminal": True,
            "reason": "retry_budget_exhausted",
            "metricKey": "announce_permanent_failure.retry_budget_exhausted",
            "message": c["message"],
            "attempt": int(attempt),
            "maxAttempts": int(max_attempts),
        }

    return {
        "retry": True,
        "terminal": False,
        "reason": "transient_retry",
        "metricKey": "announce_retry.transient",
        "message": c["message"],
        "attempt": int(attempt),
        "maxAttempts": int(max_attempts),
    }


__all__ = ["decide_announce_retry"]

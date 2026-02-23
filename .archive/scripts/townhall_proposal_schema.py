#!/usr/bin/env python3
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

ALLOWED_STATUS = {"draft", "active", "closed"}
ALLOWED_SETTLEMENT_STATUS = {"unsettled", "settled"}
ALLOWED_MARKET_MODES = {"standard", "futarchy-ready"}
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"active", "closed"},
    "active": {"closed"},
    "closed": set(),
}
MAX_TITLE = 140
MAX_BODY = 2000
MAX_CREATOR = 64
MAX_TAGS = 16
MAX_TAG_LEN = 32


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm_tags(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out: list[str] = []
    seen = set()
    for raw in value:
        tag = str(raw).strip().lower()
        if not tag:
            continue
        if len(tag) > MAX_TAG_LEN:
            tag = tag[:MAX_TAG_LEN]
        if tag in seen:
            continue
        seen.add(tag)
        out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out


def normalize_row(row: dict[str, Any], default_id: int | None = None) -> dict[str, Any]:
    r = deepcopy(row)
    now = now_iso()

    rid = r.get("id", default_id)
    try:
        rid = int(rid)
    except Exception:
        rid = int(default_id or 0)

    status = str(r.get("status") or "draft").strip().lower()
    if status not in ALLOWED_STATUS:
        status = "draft"

    created_at = str(r.get("createdAt") or now)
    updated_at = str(r.get("updatedAt") or created_at)
    settlement_status = str(r.get("settlementStatus") or "unsettled").strip().lower()
    if settlement_status not in ALLOWED_SETTLEMENT_STATUS:
        settlement_status = "unsettled"
    settled_at_raw = r.get("settledAt")
    settled_at = str(settled_at_raw).strip() if settled_at_raw not in (None, "") else None
    market_mode = str(r.get("marketMode") or "standard").strip().lower()
    if market_mode not in ALLOWED_MARKET_MODES:
        market_mode = "standard"

    return {
        "id": rid,
        "title": str(r.get("title") or "").strip()[:MAX_TITLE],
        "body": str(r.get("body") or "").strip()[:MAX_BODY],
        "status": status,
        "creator": str(r.get("creator") or "unknown").strip()[:MAX_CREATOR],
        "createdAt": created_at,
        "updatedAt": updated_at,
        "tags": _norm_tags(r.get("tags")),
        "settlementStatus": settlement_status,
        "settledAt": settled_at,
        "marketMode": market_mode,
    }


def create_from_payload(payload: dict[str, Any], next_id: int) -> tuple[dict[str, Any] | None, str | None]:
    title = str(payload.get("title") or "").strip()
    if not title:
        return None, "title_required"

    base = {
        "id": int(next_id),
        "title": title,
        "body": str(payload.get("body") or ""),
        "status": str(payload.get("status") or "draft"),
        "creator": str(payload.get("creator") or "unknown"),
        "createdAt": now_iso(),
        "updatedAt": now_iso(),
        "tags": payload.get("tags", []),
        "marketMode": payload.get("marketMode", "standard"),
    }
    row = normalize_row(base, default_id=next_id)
    if not row["title"]:
        return None, "title_required"
    return row, None


def can_transition(current_status: str, target_status: str) -> bool:
    current = str(current_status or "").strip().lower()
    target = str(target_status or "").strip().lower()
    if current not in ALLOWED_STATUS or target not in ALLOWED_STATUS:
        return False
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())


def transition_status(row: dict[str, Any], target_status: str) -> tuple[dict[str, Any] | None, str | None]:
    normalized = normalize_row(row, default_id=int(row.get("id", 0) or 0))
    target = str(target_status or "").strip().lower()
    if target not in ALLOWED_STATUS:
        return None, "invalid_status"

    current = normalized["status"]
    if not can_transition(current, target):
        return None, f"invalid_transition:{current}->{target}"

    if current == target:
        return normalized, None

    normalized["status"] = target
    normalized["updatedAt"] = now_iso()
    return normalized, None


def transition_settlement_status(row: dict[str, Any], target_settlement_status: str) -> tuple[dict[str, Any] | None, str | None]:
    normalized = normalize_row(row, default_id=int(row.get("id", 0) or 0))
    target = str(target_settlement_status or "").strip().lower()
    if target not in ALLOWED_SETTLEMENT_STATUS:
        return None, "invalid_settlement_status"

    if normalized.get("status") != "closed" and target == "settled":
        return None, "invalid_settlement_transition:proposal_not_closed"

    current = normalized.get("settlementStatus")
    if current == target:
        return normalized, None

    normalized["settlementStatus"] = target
    normalized["settledAt"] = now_iso() if target == "settled" else None
    normalized["updatedAt"] = now_iso()
    return normalized, None


def transition_market_mode(row: dict[str, Any], target_market_mode: str) -> tuple[dict[str, Any] | None, str | None]:
    normalized = normalize_row(row, default_id=int(row.get("id", 0) or 0))
    target = str(target_market_mode or "").strip().lower()
    if target not in ALLOWED_MARKET_MODES:
        return None, "invalid_market_mode"

    current = str(normalized.get("marketMode") or "standard")
    if current == target:
        return normalized, None

    if current == "futarchy-ready":
        return None, "invalid_market_mode_transition:futarchy-ready->standard"

    normalized["marketMode"] = target
    normalized["updatedAt"] = now_iso()
    return normalized, None

#!/usr/bin/env python3
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from typing import Any

ALLOWED_SIDE = {"for", "against"}
ALLOWED_SOURCE = {"human", "agent"}
MAX_ACTOR = 128
MAX_IDEMPOTENCY_KEY = 128


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_epoch_ms(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = int(value)
        if v <= 0:
            return None
        # if seconds-like, convert to ms
        return v * 1000 if v < 1_000_000_000_000 else v
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit():
        v = int(text)
        return v * 1000 if v < 1_000_000_000_000 else v
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None
    return int(dt.timestamp() * 1000)


def _norm_decimal(value: Any) -> str:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return "0"
    if d.is_nan() or d.is_infinite() or d < 0:
        return "0"
    normalized = d.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def normalize_row(row: dict[str, Any], default_id: int | None = None) -> dict[str, Any]:
    r = deepcopy(row)
    now = now_iso()

    rid = r.get("id", default_id)
    try:
        rid = int(rid)
    except Exception:
        rid = int(default_id or 0)

    proposal_id = r.get("proposalId", 0)
    try:
        proposal_id = int(proposal_id)
    except Exception:
        proposal_id = 0

    side = str(r.get("side") or "for").strip().lower()
    if side not in ALLOWED_SIDE:
        side = "for"

    source = str(r.get("source") or "agent").strip().lower()
    if source not in ALLOWED_SOURCE:
        source = "agent"

    created_at = str(r.get("createdAt") or now)

    return {
        "id": rid,
        "proposalId": proposal_id,
        "side": side,
        "amount": _norm_decimal(r.get("amount")),
        "actor": str(r.get("actor") or "unknown").strip()[:MAX_ACTOR],
        "source": source,
        "idempotencyKey": str(r.get("idempotencyKey") or "").strip()[:MAX_IDEMPOTENCY_KEY],
        "createdAt": created_at,
    }


def load_arb_id_map(path: str | Path) -> dict[str, str]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("arb_id_map_invalid_payload")
    if str(payload.get("schemaVersion") or "") != "arb-id-map.v1":
        raise ValueError("arb_id_map_invalid_schema")
    items = payload.get("items")
    if not isinstance(items, list):
        raise ValueError("arb_id_map_items_required")

    out: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("arb_id_map_item_invalid")
        pid = str(item.get("proposalId") or "").strip()
        arb_id = str(item.get("arbId") or "").strip()
        if not pid or not arb_id:
            raise ValueError("arb_id_map_item_missing_fields")
        if pid in out and out[pid] != arb_id:
            raise ValueError(f"arb_id_map_duplicate_proposal:{pid}")
        out[pid] = arb_id
    return out


def canonicalize_legacy_rows(
    rows: list[dict[str, Any]],
    proposal_to_arb_id: dict[str, str],
    observed_at_ms: int | None = None,
) -> list[dict[str, Any]]:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    observed = observed_at_ms if isinstance(observed_at_ms, int) and observed_at_ms > 0 else now_ms

    normalized: list[tuple[int, dict[str, Any]]] = []
    for idx, raw in enumerate(rows):
        if not isinstance(raw, dict):
            continue
        proposal_id = str(raw.get("proposalId") or "").strip()
        if not proposal_id:
            raise ValueError(f"proposal_id_required_at_row:{idx}")
        arb_id = proposal_to_arb_id.get(proposal_id)
        if not arb_id:
            raise ValueError(f"missing_arb_id_mapping:{proposal_id}")

        side_raw = str(raw.get("side") or "").strip().lower()
        lane = "yes" if side_raw in {"yes", "for"} else "no" if side_raw in {"no", "against"} else None
        if lane is None:
            raise ValueError(f"invalid_side_at_row:{idx}")

        amount_wei = _norm_decimal(raw.get("amount"))
        if Decimal(amount_wei) < 0:
            raise ValueError(f"invalid_amount_at_row:{idx}")

        created_at_ms = _to_epoch_ms(raw.get("createdAtMs")) or _to_epoch_ms(raw.get("createdAt")) or _to_epoch_ms(raw.get("timestamp")) or observed

        normalized.append(
            (
                idx,
                {
                    "schemaVersion": "bond.v1",
                    "sourceMode": "mock-file",
                    "arbId": str(arb_id),
                    "proposalRef": {
                        "proposalId": proposal_id,
                        "externalRef": str(raw.get("externalRef") or "") or None,
                    },
                    "lane": lane,
                    "amountWei": amount_wei,
                    "currency": "WXDAI",
                    "actor": {
                        "address": None,
                        "label": str(raw.get("actor") or "unknown")[:MAX_ACTOR],
                    },
                    "tx": {
                        "txHash": None,
                        "logIndex": idx,
                        "blockNumber": None,
                    },
                    "timestamps": {
                        "createdAtMs": created_at_ms,
                        "observedAtMs": observed,
                        "settledAtMs": None,
                    },
                    "status": "outbid",
                    "winnerSide": "unknown",
                    "payoutConditionId": None,
                    "provenance": {
                        "sourcePath": str(raw.get("_sourcePath") or "bonds.json"),
                        "notes": "legacy_migrated",
                    },
                },
            )
        )

    # deterministic ordering
    normalized.sort(key=lambda pair: (pair[1]["timestamps"]["createdAtMs"], pair[0]))

    # recompute lane-local active status: latest row per (arbId,lane) is active
    latest_idx_by_lane: dict[tuple[str, str], int] = {}
    for out_idx, (_, row) in enumerate(normalized):
        latest_idx_by_lane[(row["arbId"], row["lane"])] = out_idx

    for out_idx, (_, row) in enumerate(normalized):
        if latest_idx_by_lane.get((row["arbId"], row["lane"])) == out_idx:
            row["status"] = "active"

    return [row for _, row in normalized]


def create_from_payload(payload: dict[str, Any], next_id: int, existing_rows: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, str | None]:
    proposal_id_raw = payload.get("proposalId")
    try:
        proposal_id = int(proposal_id_raw)
    except Exception:
        return None, "proposal_id_required"
    if proposal_id <= 0:
        return None, "proposal_id_required"

    side = str(payload.get("side") or "").strip().lower()
    if side not in ALLOWED_SIDE:
        return None, "invalid_side"

    amount = _norm_decimal(payload.get("amount"))
    if Decimal(amount) <= 0:
        return None, "amount_must_be_positive"

    idempotency_key = str(payload.get("idempotencyKey") or "").strip()
    if not idempotency_key:
        return None, "idempotency_key_required"

    existing_norm = [normalize_row(r, default_id=i + 1) for i, r in enumerate(existing_rows)]
    duplicate = next((r for r in existing_norm if r.get("idempotencyKey") == idempotency_key), None)
    if duplicate:
        return None, f"duplicate_idempotency_key:{duplicate['id']}"

    row = normalize_row(
        {
            "id": int(next_id),
            "proposalId": proposal_id,
            "side": side,
            "amount": amount,
            "actor": str(payload.get("actor") or "unknown"),
            "source": str(payload.get("source") or "agent"),
            "idempotencyKey": idempotency_key,
            "createdAt": now_iso(),
        },
        default_id=next_id,
    )

    if not row["actor"]:
        return None, "actor_required"

    return row, None

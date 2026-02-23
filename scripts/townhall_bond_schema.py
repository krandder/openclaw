#!/usr/bin/env python3
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from typing import Any

ALLOWED_SIDE = {"for", "against", "yes", "no"}
ALLOWED_LANE = {"yes", "no"}
ALLOWED_STATUS = {"active", "outbid", "refundable", "withdrawn", "settled"}
ALLOWED_SOURCE = {"human", "agent"}
MAX_ACTOR = 128
MAX_IDEMPOTENCY_KEY = 128

CANONICAL_SCHEMA = "bond.v1"
CANONICAL_BATCH_SCHEMA = "bond.v1.batch"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def now_epoch_ms() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def _to_epoch_ms(value: Any) -> int | None:
    """Parse timestamp inputs to epoch-milliseconds.

    Supports:
    - unix seconds
    - unix milliseconds
    - ISO8601 strings
    """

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
    """Normalize numeric strings deterministically for on-disk serialization."""

    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return "0"
    if d.is_nan() or d.is_infinite() or d < 0:
        return "0"
    normalized = d.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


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


def normalize_row(row: dict[str, Any], default_id: int | None = None) -> dict[str, Any]:
    """Normalize legacy bond rows used by the current mock-file action layer."""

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

    if side in {"yes", "no"}:
        side = "for" if side == "yes" else "against"

    source = str(r.get("source") or "agent").strip().lower()
    if source not in ALLOWED_SOURCE:
        source = "agent"

    created_at = str(r.get("createdAt") or now)

    return {
        "id": rid,
        "proposalId": proposal_id,
        "side": "for" if side == "for" else "against",
        "amount": _norm_decimal(r.get("amount")),
        "actor": str(r.get("actor") or "unknown").strip()[:MAX_ACTOR],
        "source": source,
        "idempotencyKey": str(r.get("idempotencyKey") or "").strip()[:MAX_IDEMPOTENCY_KEY],
        "createdAt": created_at,
    }


def _canonicalize_single_legacy_row(
    raw: dict[str, Any],
    idx: int,
    observed_ms: int,
    proposal_to_arb_id: dict[str, str],
) -> dict[str, Any]:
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

    created_at_ms = _to_epoch_ms(raw.get("createdAtMs")) or _to_epoch_ms(raw.get("createdAt")) or _to_epoch_ms(raw.get("timestamp")) or observed_ms

    return {
        "schemaVersion": CANONICAL_SCHEMA,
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
            "address": str(raw.get("actorAddress") or "").strip()[:MAX_ACTOR] or None,
            "label": str(raw.get("actor") or "unknown").strip()[:MAX_ACTOR],
        },
        "tx": {
            "txHash": str(raw.get("txHash") or raw.get("transactionHash") or "") or None,
            "logIndex": int(raw.get("logIndex") or idx),
            "blockNumber": int(raw.get("blockNumber") or 0) if raw.get("blockNumber") is not None else None,
        },
        "timestamps": {
            "createdAtMs": created_at_ms,
            "observedAtMs": observed_ms,
            "settledAtMs": _to_epoch_ms(raw.get("settledAtMs")) or None,
        },
        "status": "outbid",
        "winnerSide": "unknown",
        "payoutConditionId": str(raw.get("payoutConditionId") or raw.get("conditionId") or "") or None,
        "provenance": {
            "sourcePath": str(raw.get("_sourcePath") or "bonds.json"),
            "notes": "legacy_migrated",
        },
    }


def canonicalize_legacy_rows(
    rows: list[dict[str, Any]],
    proposal_to_arb_id: dict[str, str],
    observed_at_ms: int | None = None,
) -> list[dict[str, Any]]:
    """Convert legacy `bonds.json` rows into canonical `bond.v1` records."""

    observed = observed_at_ms if isinstance(observed_at_ms, int) and observed_at_ms > 0 else now_epoch_ms()

    normalized: list[tuple[int, dict[str, Any]]] = []
    for idx, raw in enumerate(rows):
        if not isinstance(raw, dict):
            continue

        converted = _canonicalize_single_legacy_row(raw, idx, observed, proposal_to_arb_id)
        normalized.append((idx, converted))

    # deterministic ordering by creation time and source order
    normalized.sort(key=lambda pair: (pair[1]["timestamps"]["createdAtMs"], pair[0]))

    # recompute lane-local active status: latest row per (arbId,lane) is active
    latest_idx_by_lane: dict[tuple[str, str], int] = {}
    for out_idx, (_, row) in enumerate(normalized):
        latest_idx_by_lane[(row["arbId"], row["lane"])] = out_idx

    for out_idx, (_, row) in enumerate(normalized):
        if latest_idx_by_lane.get((row["arbId"], row["lane"])) == out_idx:
            row["status"] = "active"

    return [row for _, row in normalized]


def normalize_canonical_row(row: dict[str, Any], default_observed_ms: int | None = None) -> dict[str, Any]:
    """Validate/fill defaults for canonical rows.

    This keeps on-disk shape stable while being forgiving for partial rows.
    """

    now_ms = now_epoch_ms() if default_observed_ms is None else int(default_observed_ms)

    if not isinstance(row, dict):
        raise ValueError("bond_row_not_object")

    if str(row.get("schemaVersion") or "") != CANONICAL_SCHEMA:
        raise ValueError("not_canonical_schema")

    lane = str(row.get("lane") or "").strip().lower()
    if lane not in ALLOWED_LANE:
        raise ValueError("invalid_lane")

    status = str(row.get("status") or "active").strip().lower()
    if status not in ALLOWED_STATUS:
        status = "active"

    proposed_id = str((row.get("proposalRef") or {}).get("proposalId") or row.get("proposalId") or "").strip()

    out: dict[str, Any] = {
        "schemaVersion": CANONICAL_SCHEMA,
        "sourceMode": str(row.get("sourceMode") or "mock-file").strip() or "mock-file",
        "arbId": str(row.get("arbId") or "").strip(),
        "proposalRef": {
            "proposalId": proposed_id,
            "externalRef": ((row.get("proposalRef") or {}).get("externalRef") or None),
        },
        "lane": lane,
        "amountWei": _norm_decimal((row.get("amountWei") if "amountWei" in row else row.get("amount") or "0")),
        "currency": str(row.get("currency") or "WXDAI"),
        "actor": {
            "address": (row.get("actor") or {}).get("address") if isinstance(row.get("actor"), dict) else None,
            "label": str(((row.get("actor") or {}).get("label") or "") if isinstance(row.get("actor"), dict) else "")[:MAX_ACTOR],
        },
        "tx": {
            "txHash": ((row.get("tx") or {}).get("txHash") if isinstance(row.get("tx"), dict) else None),
            "logIndex": int(((row.get("tx") or {}).get("logIndex") or 0) if isinstance(row.get("tx"), dict) else 0),
            "blockNumber": ((row.get("tx") or {}).get("blockNumber") if isinstance(row.get("tx"), dict) else None),
        },
        "timestamps": {
            "createdAtMs": _to_epoch_ms((row.get("timestamps") or {}).get("createdAtMs")) or now_ms,
            "observedAtMs": _to_epoch_ms((row.get("timestamps") or {}).get("observedAtMs")) or now_ms,
            "settledAtMs": _to_epoch_ms((row.get("timestamps") or {}).get("settledAtMs")),
        },
        "status": status,
        "winnerSide": str(row.get("winnerSide") or "unknown").strip().lower() or "unknown",
        "payoutConditionId": row.get("payoutConditionId"),
        "provenance": {
            "sourcePath": ((row.get("provenance") or {}).get("sourcePath") or "bonds.json"),
            "notes": ((row.get("provenance") or {}).get("notes") or ""),
        },
    }

    if not out["arbId"]:
        raise ValueError("arb_id_required")
    return out


def as_canonical_rows(rows: list[dict[str, Any]], proposal_to_arb_id: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Best-effort normalization path for adapters.

    - Canonical rows are validated and normalized in-place.
    - Legacy rows require a proposal->arbId map and are migrated to canonical in batch.
    """

    if not proposal_to_arb_id:
        return [
            row
            if str(row.get("schemaVersion") or "") == CANONICAL_SCHEMA
            else normalize_row(row, default_id=idx + 1)
            for idx, row in enumerate(rows)
            if isinstance(row, dict)
        ]

    canonical_rows: list[dict[str, Any]] = []
    legacy_rows: list[dict[str, Any]] = []

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if str(row.get("schemaVersion") or "") == CANONICAL_SCHEMA:
            canonical_rows.append(normalize_canonical_row(row, default_observed_ms=None))
            continue
        legacy_rows.append(row)

    if legacy_rows:
        canonical_rows.extend(canonicalize_legacy_rows(legacy_rows, proposal_to_arb_id))

    return canonical_rows


def build_batch(rows: list[dict[str, Any]]) -> dict[str, Any]:
    active = sum(1 for r in rows if isinstance(r, dict) and r.get("status") == "active")
    return {
        "schemaVersion": CANONICAL_BATCH_SCHEMA,
        "count": len(rows),
        "activeCount": active,
        "rows": rows,
    }


def create_from_payload(
    payload: dict[str, Any],
    next_id: int,
    existing_rows: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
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

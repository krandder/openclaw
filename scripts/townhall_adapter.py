#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os
from urllib.request import Request, urlopen

from townhall_bond_schema import (
    ALLOWED_SOURCE,
    CANONICAL_SCHEMA,
    canonicalize_legacy_rows,
    load_arb_id_map,
    normalize_canonical_row,
    normalize_row,
)


@dataclass(frozen=True)
class AdapterConfig:
    mode: str
    data_dir: Path


class TownhallAdapter:
    """Minimal adapter contract for Townhall MVP data access.

    This keeps MVP deterministic while preparing a future SX-backed adapter.
    """

    mode: str = "unknown"

    def load_proposals(self) -> list[dict]:
        raise NotImplementedError

    def save_proposals(self, rows: list[dict]) -> None:
        raise NotImplementedError

    def load_bonds(self) -> list[dict]:
        raise NotImplementedError

    def save_bonds(self, rows: list[dict]) -> None:
        raise NotImplementedError


class FileStoreAdapter(TownhallAdapter):
    mode = "mock-file"

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.proposals_file = self.data_dir / "proposals.json"
        self.bonds_file = self.data_dir / "bonds.json"
        self.activity_file = self.data_dir / "activity.jsonl"
        self._arb_id_map: dict[str, str] | None = None
        self.ensure_store()
        self._load_arb_id_map()

    def _load_arb_id_map(self) -> None:
        # Optional canonical emission path for bonds. If missing, legacy read remains as-is.
        map_path = (os.getenv("TOWNHALL_ARB_ID_MAP") or "").strip()
        if not map_path:
            self._arb_id_map = None
            return
        path = Path(map_path).expanduser()
        if not path.exists():
            raise ValueError("arb_id_map_not_found")
        self._arb_id_map = load_arb_id_map(path)

    def ensure_store(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.proposals_file.exists():
            self.proposals_file.write_text("[]\n", encoding="utf-8")
        if not self.bonds_file.exists():
            self.bonds_file.write_text("[]\n", encoding="utf-8")
        if not self.activity_file.exists():
            self.activity_file.write_text("", encoding="utf-8")

    def _load_json_list(self, path: Path) -> list[dict]:
        self.ensure_store()
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(payload, list):
            return []
        return [row for row in payload if isinstance(row, dict)]

    def _save_json_list(self, path: Path, rows: list[dict]) -> None:
        self.ensure_store()
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def load_proposals(self) -> list[dict]:
        return self._load_json_list(self.proposals_file)

    def save_proposals(self, rows: list[dict]) -> None:
        self._save_json_list(self.proposals_file, rows)

    def load_bonds(self) -> list[dict]:
        raw = self._load_json_list(self.bonds_file)
        if not raw:
            return []

        canonical_rows: list[dict] = []
        legacy_rows: list[dict] = []

        # Mixed-mode tolerant read:
        # - canonical rows are normalized/validated
        # - legacy rows can be auto-canonicalized only if map is configured
        # - otherwise legacy rows are returned in legacy shape
        for idx, row in enumerate(raw):
            if str(row.get("schemaVersion") or "") == CANONICAL_SCHEMA:
                canonical_rows.append(normalize_canonical_row(row, default_observed_ms=None))
            elif self._arb_id_map is None:
                canonical_rows.append(normalize_row(row, default_id=idx + 1))
            else:
                legacy_rows.append(row)

        if legacy_rows and self._arb_id_map is not None:
            canonical_rows.extend(canonicalize_legacy_rows(legacy_rows, self._arb_id_map))

        return canonical_rows

    def save_bonds(self, rows: list[dict]) -> None:
        # Persist whichever shape is provided; callers can persist canonical rows directly.
        self._save_json_list(self.bonds_file, rows)


class SxCompatibleAdapter(FileStoreAdapter):
    """SX-compatible read path with deterministic fallback.

    - Primary read source (optional): JSON snapshot file path from
      `TOWNHALL_SX_SNAPSHOT`.
    - Fallback: local file store (same behavior as mock adapter).

    Writes remain local-file for MVP determinism.
    """

    mode = "sx-compatible"

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir)
        snapshot_env = (os.getenv("TOWNHALL_SX_SNAPSHOT") or "").strip()
        snapshot_url = (os.getenv("TOWNHALL_SX_SNAPSHOT_URL") or "").strip()
        self.snapshot_file = Path(snapshot_env).expanduser() if snapshot_env else None
        self.snapshot_url = snapshot_url or None

    def _normalize_snapshot_row(self, row: dict, default_id: int) -> dict:
        rid = row.get("id", row.get("proposalId", default_id))
        try:
            rid = int(rid)
        except Exception:
            rid = default_id

        now = row.get("updatedAt") or row.get("createdAt") or ""
        source = str(row.get("source") or "mock-file")
        if source not in ALLOWED_SOURCE:
            source = "mock-file"

        return {
            "id": rid,
            "title": str(row.get("title") or row.get("question") or f"SX Proposal {rid}"),
            "body": str(row.get("body") or row.get("description") or ""),
            "creator": str(row.get("creator") or row.get("author") or "sx-compatible"),
            "status": str(row.get("status") or "active").lower(),
            "settlementStatus": str(row.get("settlementStatus") or "unsettled").lower(),
            "marketMode": str(row.get("marketMode") or "standard").lower(),
            "source": source,
            "createdAt": str(row.get("createdAt") or now or ""),
            "updatedAt": str(row.get("updatedAt") or now or ""),
            "tags": row.get("tags") if isinstance(row.get("tags"), list) else [],
        }

    def _normalize_snapshot_payload(self, payload: object) -> list[dict]:
        rows: list[dict] = []
        if isinstance(payload, dict):
            inner = payload.get("proposals")
            if isinstance(inner, list):
                payload = inner

        if not isinstance(payload, list):
            return rows

        for idx, row in enumerate(payload, start=1):
            if not isinstance(row, dict):
                continue
            rows.append(self._normalize_snapshot_row(row, idx))
        return rows

    def _load_snapshot_rows(self) -> list[dict]:
        if self.snapshot_file and self.snapshot_file.exists():
            try:
                payload = json.loads(self.snapshot_file.read_text(encoding="utf-8"))
            except Exception:
                payload = None
            if payload is not None:
                rows = self._normalize_snapshot_payload(payload)
                if rows:
                    return rows

        if self.snapshot_url:
            try:
                req = Request(self.snapshot_url, headers={"accept": "application/json"})
                with urlopen(req, timeout=4.0) as resp:
                    body = resp.read().decode("utf-8")
                payload = json.loads(body)
                return self._normalize_snapshot_payload(payload)
            except Exception:
                return []

        return []

    def load_proposals(self) -> list[dict]:
        rows = self._load_snapshot_rows()
        if rows:
            return rows
        return super().load_proposals()


def build_adapter(mode: str, data_dir: Path) -> TownhallAdapter:
    normalized = (mode or "mock").strip().lower()
    if normalized in {"sx", "sx-compatible", "snapshot"}:
        return SxCompatibleAdapter(data_dir)
    return FileStoreAdapter(data_dir)

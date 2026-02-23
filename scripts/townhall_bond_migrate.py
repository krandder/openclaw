#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from townhall_bond_schema import CANONICAL_BATCH_SCHEMA, canonicalize_legacy_rows, build_batch, load_arb_id_map


@dataclass(frozen=True)
class MigrationResult:
    ok: bool
    count: int
    active_count: int
    dry_run: bool

    def to_dict(self) -> dict[str, int | bool]:
        return {
            "ok": self.ok,
            "count": self.count,
            "activeCount": self.active_count,
        }


def _now_ts_tag() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _read_legacy_rows(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("input_must_be_json_list")
    return payload


def migrate(
    in_path: Path,
    arb_map_path: Path,
    *,
    out_path: Path | None = None,
    dry_run: bool = False,
) -> MigrationResult:
    rows = _read_legacy_rows(in_path)
    proposal_to_arb = load_arb_id_map(arb_map_path)
    canonical = canonicalize_legacy_rows(rows, proposal_to_arb)
    batch = build_batch(canonical)

    if batch.get("schemaVersion") != CANONICAL_BATCH_SCHEMA:
        raise RuntimeError("unexpected_batch_schema")
    if dry_run:
        return MigrationResult(ok=True, count=batch["count"], active_count=batch["activeCount"], dry_run=True)

    if out_path is None:
        raise ValueError("out_required_without_dry_run")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    out_payload = json.dumps(batch, ensure_ascii=False, indent=2) + "\n"
    try:
        tmp_path.write_text(out_payload, encoding="utf-8")
        # Backup existing output before replacing when doing real migration.
        if out_path.exists():
            backup = out_path.with_suffix(out_path.suffix + f".backup.{_now_ts_tag()}")
            shutil.copy2(out_path, backup)
        shutil.move(str(tmp_path), str(out_path))
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)

    return MigrationResult(ok=True, count=batch["count"], active_count=batch["activeCount"], dry_run=False)


def main() -> int:
    ap = argparse.ArgumentParser(description="Migrate legacy Townhall bonds.json rows to canonical bond.v1")
    ap.add_argument("--in", dest="in_path", required=True, help="Input legacy bonds.json path")
    ap.add_argument("--arb-map", required=True, help="arb-id-map.v1 JSON path")
    ap.add_argument("--out", dest="out_path", required=False, help="Output canonical JSON path")
    ap.add_argument("--dry-run", action="store_true", help="Report counts only; do not write output")
    args = ap.parse_args()

    in_path = Path(args.in_path)
    if not in_path.exists():
        raise SystemExit("input_not_found")

    arb_map_path = Path(args.arb_map)
    if not arb_map_path.exists():
        raise SystemExit("arb_map_not_found")

    try:
        out = migrate(
            in_path,
            arb_map_path,
            out_path=Path(args.out_path) if args.out_path else None,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        raise SystemExit(str(exc))

    print(json.dumps(out.to_dict(), sort_keys=True, ensure_ascii=False))

    if not args.dry_run:
        assert args.out_path
        print(args.out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

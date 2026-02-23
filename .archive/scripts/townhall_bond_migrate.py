#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path

from townhall_bond_schema import canonicalize_legacy_rows, load_arb_id_map


def main() -> int:
    ap = argparse.ArgumentParser(description="Migrate legacy Townhall bonds.json rows to canonical bond.v1")
    ap.add_argument("--in", dest="in_path", required=True, help="Input legacy bonds.json path")
    ap.add_argument("--arb-map", required=True, help="arb-id-map.v1 JSON path")
    ap.add_argument("--out", dest="out_path", required=False, help="Output canonical JSON path")
    ap.add_argument("--dry-run", action="store_true", help="Do not write output file")
    args = ap.parse_args()

    in_path = Path(args.in_path)
    if not in_path.exists():
        raise SystemExit("input_not_found")

    rows = json.loads(in_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise SystemExit("input_must_be_json_list")

    proposal_to_arb = load_arb_id_map(args.arb_map)
    canonical = canonicalize_legacy_rows(rows, proposal_to_arb)

    active = sum(1 for r in canonical if r.get("status") == "active")
    out = {
        "schemaVersion": "bond.v1.batch",
        "count": len(canonical),
        "activeCount": active,
        "rows": canonical,
    }

    print(json.dumps({"ok": True, "count": len(canonical), "activeCount": active}, ensure_ascii=False))

    if args.dry_run:
        return 0

    if not args.out_path:
        raise SystemExit("out_required_without_dry_run")

    out_path = Path(args.out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(str(out_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

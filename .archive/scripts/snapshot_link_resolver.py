#!/usr/bin/env python3
"""Resolve Snapshot<->Futarchy links preferring registry mapping over legacy mapping."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

ROOT = Path('/home/ubuntu/.openclaw/workspace')
DEFAULT_REGISTRY = ROOT / 'data/snapshot_link_registry_cache.json'
DEFAULT_LEGACY = ROOT / 'data/snapshot_link_legacy_map.json'
DEFAULT_METRICS = ROOT / 'data/snapshot-link-resolve-metrics.json'


def _load_json(path: Path) -> Any:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}


def _norm_snapshot_id(v: str | None) -> str | None:
    if not v:
        return None
    s = str(v).strip().lower()
    if not s.startswith('0x'):
        return None
    if len(s) < 66:
        s = s + ('0' * (66 - len(s)))
    return s[:66]


def _registry_lookup(registry: dict[str, Any], snapshot_id: str | None, futarchy_id: str | None) -> dict[str, Any]:
    by_snapshot = registry.get('bySnapshot') if isinstance(registry, dict) else {}
    by_futarchy = registry.get('byFutarchy') if isinstance(registry, dict) else {}
    if snapshot_id and isinstance(by_snapshot, dict) and snapshot_id in by_snapshot:
        return {'exists': True, 'snapshotId': snapshot_id, 'futarchyId': str(by_snapshot[snapshot_id])}
    if futarchy_id and isinstance(by_futarchy, dict) and futarchy_id in by_futarchy:
        return {'exists': True, 'snapshotId': _norm_snapshot_id(by_futarchy[futarchy_id]), 'futarchyId': futarchy_id}
    return {'exists': False}


def _legacy_lookup(legacy: dict[str, Any], snapshot_id: str | None, futarchy_id: str | None) -> dict[str, Any]:
    rows = legacy.get('items') if isinstance(legacy, dict) else []
    if not isinstance(rows, list):
        rows = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        sid = _norm_snapshot_id(row.get('snapshotId'))
        fid = str(row.get('futarchyId')) if row.get('futarchyId') is not None else None
        if snapshot_id and sid == snapshot_id:
            return {'exists': True, 'snapshotId': sid, 'futarchyId': fid}
        if futarchy_id and fid == futarchy_id:
            return {'exists': True, 'snapshotId': sid, 'futarchyId': fid}
    return {'exists': False}


def _update_metrics(metrics_path: Path, source: str) -> dict[str, Any]:
    try:
        metrics = json.loads(metrics_path.read_text(encoding='utf-8')) if metrics_path.exists() else {}
        if not isinstance(metrics, dict):
            metrics = {}
    except Exception:
        metrics = {}
    counts = metrics.get('counts') if isinstance(metrics.get('counts'), dict) else {}
    counts[source] = int(counts.get(source, 0)) + 1
    metrics['counts'] = counts
    metrics['updatedAt'] = __import__('datetime').datetime.now(__import__('datetime').timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return {'counts': counts, 'updatedAt': metrics['updatedAt']}


def resolve(snapshot_id: str | None, futarchy_id: str | None, registry_path: Path, legacy_path: Path, metrics_path: Path | None = None) -> dict[str, Any]:
    sid = _norm_snapshot_id(snapshot_id)
    fid = str(futarchy_id) if futarchy_id is not None else None
    registry = _load_json(registry_path)
    legacy = _load_json(legacy_path)

    r = _registry_lookup(registry, sid, fid)
    if r.get('exists'):
        out = {'ok': True, 'source': 'registry', 'snapshotId': r.get('snapshotId'), 'futarchyId': r.get('futarchyId')}
        if metrics_path:
            out['metrics'] = _update_metrics(metrics_path, out['source'])
        return out

    l = _legacy_lookup(legacy, sid, fid)
    if l.get('exists'):
        out = {'ok': True, 'source': 'legacy_fallback', 'snapshotId': l.get('snapshotId'), 'futarchyId': l.get('futarchyId')}
        if metrics_path:
            out['metrics'] = _update_metrics(metrics_path, out['source'])
        return out

    out = {'ok': True, 'source': 'none', 'snapshotId': sid, 'futarchyId': fid, 'exists': False}
    if metrics_path:
        out['metrics'] = _update_metrics(metrics_path, out['source'])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--snapshot-id', default=None)
    ap.add_argument('--futarchy-id', default=None)
    ap.add_argument('--registry-path', default=str(DEFAULT_REGISTRY))
    ap.add_argument('--legacy-path', default=str(DEFAULT_LEGACY))
    ap.add_argument('--metrics-path', default=str(DEFAULT_METRICS))
    args = ap.parse_args()

    if not args.snapshot_id and args.futarchy_id is None:
        print(json.dumps({'ok': False, 'error': 'provide --snapshot-id or --futarchy-id'}))
        return 2

    out = resolve(args.snapshot_id, args.futarchy_id, Path(args.registry_path), Path(args.legacy_path), Path(args.metrics_path) if args.metrics_path else None)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

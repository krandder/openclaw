#!/usr/bin/env python3
"""Deterministic browser-relay token checker/repair.

Checks for gateway/auth token mismatch against device-auth operator token.
If --apply is provided, syncs ~/.openclaw/openclaw.json gateway.auth.token
with ~/.openclaw/identity/device-auth.json tokens.operator.token and restarts gateway.

No LLM calls.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

CFG = Path('/home/ubuntu/.openclaw/openclaw.json')
DEVICE_AUTH = Path('/home/ubuntu/.openclaw/identity/device-auth.json')


def _now_tag() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding='utf-8'))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true', help='Apply repair if mismatch found')
    args = ap.parse_args()

    if not CFG.exists() or not DEVICE_AUTH.exists():
        print('ERROR missing_config_or_device_auth')
        return 2

    cfg = _load_json(CFG)
    dev = _load_json(DEVICE_AUTH)

    gw = str((((cfg.get('gateway') or {}).get('auth') or {}).get('token')) or '').strip()
    op = str(((((dev.get('tokens') or {}).get('operator') or {}).get('token')) or '')).strip()

    if not gw or not op:
        print('ERROR missing_gateway_or_operator_token')
        return 2

    if gw == op:
        print('OK token_match')
        return 0

    print(f'MISMATCH gateway={gw[:8]}... operator={op[:8]}...')
    if not args.apply:
        print('WOULD_REPAIR set gateway.auth.token = device-auth operator token')
        return 0

    # backup + apply
    bak = CFG.with_suffix(CFG.suffix + f'.bak.tokenfix.{_now_tag()}')
    shutil.copy2(CFG, bak)

    cfg.setdefault('gateway', {}).setdefault('auth', {})['token'] = op
    CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    subprocess.run(['/usr/local/bin/openclaw', 'gateway', 'restart'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f'REPAIRED backup={bak}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

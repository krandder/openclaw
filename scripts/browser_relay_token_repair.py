#!/usr/bin/env python3
"""Browser relay auth healthcheck + self-heal helper.

The browser-control websocket/CDP path requires the same token in:
- gateway config: ~/.openclaw/openclaw.json
- device operator token: ~/.openclaw/identity/device-auth.json

This script provides a deterministic check and optional repair + restart flow.
It does not call any external LLM APIs.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

HOME = Path.home()
CFG_PATH = HOME / '.openclaw' / 'openclaw.json'
DEVICE_AUTH_PATH = HOME / '.openclaw' / 'identity' / 'device-auth.json'
OPENCLAW_BIN = shutil.which('openclaw') or '/usr/local/bin/openclaw'


def _now_tag() -> str:
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def _read_json(p: Path) -> Dict[str, Any]:
    return json.loads(p.read_text(encoding='utf-8'))


def _to_str(v: Any) -> str:
    return str(v or '').strip()


def _prefix(s: str, n: int = 8) -> str:
    return _to_str(s)[:n]


def _gateway_token(cfg: Dict[str, Any]) -> str:
    return _to_str((((cfg.get('gateway') or {}).get('auth') or {}).get('token')))


def _operator_token(dev: Dict[str, Any]) -> str:
    return _to_str(((dev.get('tokens') or {}).get('operator') or {}).get('token'))


def _apply_cfg_token(cfg_path: Path, token: str) -> None:
    cfg = _read_json(cfg_path)
    cfg.setdefault('gateway', {}).setdefault('auth', {})['token'] = token
    bak = cfg_path.with_suffix(cfg_path.suffix + f'.bak.tokenfix.{_now_tag()}')
    shutil.copy2(cfg_path, bak)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def _restart_gateway() -> bool:
    try:
        p = subprocess.run(
            [OPENCLAW_BIN, 'gateway', 'restart'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=False,
        )
        return p.returncode == 0
    except Exception:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description='Check + repair browser relay token mismatch')
    ap.add_argument('--apply', action='store_true', help='apply repair if mismatch found')
    ap.add_argument('--strict', action='store_true', help='exit non-zero on mismatch (useful for monitoring)')
    ap.add_argument('--json', action='store_true', help='emit compact JSON on one line')
    args = ap.parse_args()

    if not CFG_PATH.exists() or not DEVICE_AUTH_PATH.exists():
        if args.json:
            print(json.dumps({'ok': False, 'error': 'missing_config_or_device_auth'}))
        else:
            print('ERROR missing_config_or_device_auth')
        return 1

    try:
        cfg = _read_json(CFG_PATH)
        dev = _read_json(DEVICE_AUTH_PATH)
    except Exception as e:
        if args.json:
            print(json.dumps({'ok': False, 'error': 'read_failed', 'detail': f'{type(e).__name__}'}))
        else:
            print(f'ERROR read_failed {type(e).__name__}')
        return 1

    gw_token = _gateway_token(cfg)
    op_token = _operator_token(dev)
    ok = bool(gw_token and op_token)

    if not ok:
        if args.json:
            print(json.dumps({'ok': False, 'error': 'missing_gateway_or_operator_token'}))
        else:
            print('ERROR missing_gateway_or_operator_token')
        return 1

    mismatch = gw_token != op_token

    if args.json:
        out = {
            'ok': not mismatch,
            'mismatch': mismatch,
            'gatewayTokenPrefix': _prefix(gw_token),
            'operatorTokenPrefix': _prefix(op_token),
            'note': 'token_match' if not mismatch else 'device_token_mismatch_risk',
            'configPath': str(CFG_PATH),
            'apply': bool(args.apply),
        }
        if mismatch and not args.apply:
            out['recommendation'] = 'sync_with_operator_and_restart'
        print(json.dumps(out, sort_keys=True))
    else:
        if mismatch:
            print(f'MISMATCH gateway={_prefix(gw_token)}... operator={_prefix(op_token)}...')
            if args.apply:
                _apply_cfg_token(CFG_PATH, op_token)
                restarted = _restart_gateway()
                print(f'REPAIRED restart={"ok" if restarted else "failed"}')
                if not restarted:
                    return 1
            else:
                print('WOULD_REPAIR set gateway.auth.token = device-auth operator token')
        else:
            print('OK token_match')

    if mismatch and args.apply:
        return 0
    if mismatch and args.strict:
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

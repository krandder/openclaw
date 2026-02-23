#!/usr/bin/env python3
from __future__ import annotations

import argparse, subprocess, time
from pathlib import Path

ROOT=Path('/home/ubuntu/.openclaw/workspace')
FINALIZER=ROOT/'scripts/lane_run_finalize.py'


def main()->int:
    ap=argparse.ArgumentParser(description='Watch session file; finalize lane when idle/end')
    ap.add_argument('--run-id', required=True)
    ap.add_argument('--session-file', required=True)
    ap.add_argument('--idle-sec', type=int, default=8)
    ap.add_argument('--max-sec', type=int, default=1800)
    args=ap.parse_args()

    p=Path(args.session_file)
    start=time.time()
    last_size=-1
    last_change=time.time()

    while True:
      now=time.time()
      if now-start > max(10,args.max_sec):
        break
      if p.exists():
        try:
          sz=p.stat().st_size
        except Exception:
          sz=last_size
        if sz != last_size:
          last_size=sz
          last_change=now
      if now-last_change >= max(2,args.idle_sec):
        break
      time.sleep(2)

    try:
      subprocess.run(['python3', str(FINALIZER), '--run-id', str(args.run_id)], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except Exception:
      pass
    return 0

if __name__=='__main__':
    raise SystemExit(main())

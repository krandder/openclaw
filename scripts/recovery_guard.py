#!/usr/bin/env python3
"""Deterministic recovery breaker engine.

Implements per-action-class CLOSED/OPEN/HALF_OPEN with:
- cooldown windows
- retry budgets
- threshold-driven OPEN transitions
- single-probe HALF_OPEN handling
- safe-mode precedence for execution-affecting action classes
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from dataclasses import dataclass


DEFAULT_FAILURE_WINDOW_SEC = 15 * 60
DEFAULT_ATTEMPT_WINDOW_SEC = 30 * 60
DEFAULT_OPEN_SEC = 20 * 60
EXECUTION_AFFECTING_CLASSES = {
    "gateway-restart",
    "executor-restart",
    "cron-force-run",
    "provider-fallback-switch",
}


@dataclass
class GuardConfig:
    action_class: str
    state_file: str
    cooldown_sec: int
    retry_budget: int
    open_sec: int
    failure_threshold: int
    failure_window_sec: int
    attempt_threshold: int
    attempt_window_sec: int
    min_success_rate: float
    execution_affecting: bool



def _now(ts: int | None) -> int:
    return int(time.time() if ts is None else ts)



def _default_state() -> dict:
    return {
        "version": 2,
        "updatedAt": 0,
        "safeMode": {
            "active": False,
            "reason": None,
            "updatedAt": 0,
        },
        "actions": {},
    }



def _default_action_state() -> dict:
    return {
        "state": "CLOSED",
        "openUntil": 0,
        "cooldownUntil": 0,
        "halfOpenProbeActive": False,
        "attempts": [],
        "successes": [],
        "failures": [],
        "lastResult": None,
        "lastReason": None,
    }



def _load_state(path: str) -> dict:
    if not os.path.exists(path):
        return _default_state()
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return _default_state()
    except Exception:
        return _default_state()

    if "actions" not in data or not isinstance(data["actions"], dict):
        data["actions"] = {}
    if "safeMode" not in data or not isinstance(data["safeMode"], dict):
        data["safeMode"] = {"active": False, "reason": None, "updatedAt": 0}
    data["safeMode"].setdefault("active", False)
    data["safeMode"].setdefault("reason", None)
    data["safeMode"].setdefault("updatedAt", 0)
    data.setdefault("version", 2)
    data.setdefault("updatedAt", 0)
    return data



def _save_state(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with tempfile.NamedTemporaryFile("w", delete=False, dir=os.path.dirname(path), encoding="utf-8") as tmp:
        json.dump(data, tmp, indent=2)
        tmp.write("\n")
        tmp_path = tmp.name
    os.replace(tmp_path, path)



def _prune(values: list[int], now: int, window_sec: int) -> list[int]:
    floor = now - max(1, int(window_sec))
    return [int(v) for v in values if int(v) >= floor]



def _normalize(st: dict, cfg: GuardConfig, now: int) -> None:
    st["attempts"] = _prune(st.get("attempts", []), now, cfg.attempt_window_sec)
    st["successes"] = _prune(st.get("successes", []), now, cfg.attempt_window_sec)
    st["failures"] = _prune(st.get("failures", []), now, max(cfg.attempt_window_sec, cfg.failure_window_sec))
    st["openUntil"] = int(st.get("openUntil") or 0)
    st["cooldownUntil"] = int(st.get("cooldownUntil") or 0)
    st["halfOpenProbeActive"] = bool(st.get("halfOpenProbeActive"))
    st["state"] = str(st.get("state") or "CLOSED")



def _summary(st: dict, cfg: GuardConfig, now: int) -> dict:
    attempts = _prune(st.get("attempts", []), now, cfg.attempt_window_sec)
    failures = _prune(st.get("failures", []), now, cfg.failure_window_sec)
    successes = _prune(st.get("successes", []), now, cfg.attempt_window_sec)
    success_rate = (len(successes) / len(attempts)) if attempts else 1.0
    return {
        "attemptsWindow": len(attempts),
        "failuresWindow": len(failures),
        "successRateWindow": round(success_rate, 6),
    }



def _threshold_open_reason(st: dict, cfg: GuardConfig, now: int) -> str | None:
    attempts = _prune(st.get("attempts", []), now, cfg.attempt_window_sec)
    failures = _prune(st.get("failures", []), now, cfg.failure_window_sec)
    successes = _prune(st.get("successes", []), now, cfg.attempt_window_sec)

    if len(failures) >= cfg.failure_threshold:
        return "threshold_failures"

    if len(attempts) >= cfg.attempt_threshold:
        success_rate = (len(successes) / len(attempts)) if attempts else 1.0
        if success_rate < cfg.min_success_rate:
            return "threshold_success_rate"

    return None



def _set_open(st: dict, now: int, cfg: GuardConfig, reason: str) -> None:
    st["state"] = "OPEN"
    st["openUntil"] = now + cfg.open_sec
    st["halfOpenProbeActive"] = False
    st["lastReason"] = reason



def _safe_mode_active(state: dict) -> bool:
    sm = state.get("safeMode") or {}
    return bool(sm.get("active"))



def _status(cfg: GuardConfig, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    st = state["actions"].get(cfg.action_class) or _default_action_state()
    _normalize(st, cfg, now)

    if st["state"] == "OPEN" and now >= st["openUntil"]:
        st["state"] = "HALF_OPEN"
        st["halfOpenProbeActive"] = False

    summary = _summary(st, cfg, now)
    out = {
        "ok": True,
        "actionClass": cfg.action_class,
        "now": now,
        "state": st["state"],
        "openUntil": st["openUntil"],
        "cooldownUntil": st["cooldownUntil"],
        "halfOpenProbeActive": st["halfOpenProbeActive"],
        "safeModeActive": _safe_mode_active(state),
        "executionAffecting": cfg.execution_affecting,
        "failureThreshold": cfg.failure_threshold,
        "failureWindowSec": cfg.failure_window_sec,
        "attemptThreshold": cfg.attempt_threshold,
        "attemptWindowSec": cfg.attempt_window_sec,
        "minSuccessRate": cfg.min_success_rate,
        **summary,
    }

    state["actions"][cfg.action_class] = st
    state["updatedAt"] = now
    _save_state(cfg.state_file, state)
    return out



def decide(cfg: GuardConfig, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    st = state["actions"].get(cfg.action_class) or _default_action_state()
    _normalize(st, cfg, now)

    before = st["state"]

    if st["state"] == "OPEN" and now >= st["openUntil"]:
        st["state"] = "HALF_OPEN"
        st["halfOpenProbeActive"] = False

    threshold_reason = _threshold_open_reason(st, cfg, now)
    if st["state"] == "CLOSED" and threshold_reason:
        _set_open(st, now, cfg, threshold_reason)

    summary = _summary(st, cfg, now)

    if _safe_mode_active(state) and cfg.execution_affecting:
        out = {
            "allow": False,
            "reason": "safe_mode_active",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **summary,
        }
    elif st["state"] == "OPEN" and now < st["openUntil"]:
        out = {
            "allow": False,
            "reason": "breaker_open",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **summary,
        }
    elif now < st["cooldownUntil"]:
        out = {
            "allow": False,
            "reason": "cooldown_active",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **summary,
        }
    elif st["state"] == "HALF_OPEN" and st["halfOpenProbeActive"]:
        out = {
            "allow": False,
            "reason": "half_open_probe_consumed",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **summary,
        }
    elif summary["attemptsWindow"] >= cfg.retry_budget:
        _set_open(st, now, cfg, "retry_budget_exhausted")
        out = {
            "allow": False,
            "reason": "retry_budget_exhausted",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **summary,
        }
    else:
        st["attempts"].append(now)
        st["cooldownUntil"] = now + max(0, cfg.cooldown_sec)
        if st["state"] == "HALF_OPEN":
            st["halfOpenProbeActive"] = True
        st["lastReason"] = "allowed"
        out = {
            "allow": True,
            "reason": "allowed",
            "stateBefore": before,
            "stateAfter": st["state"],
            "openUntil": st["openUntil"],
            "cooldownUntil": st["cooldownUntil"],
            **_summary(st, cfg, now),
        }

    state["actions"][cfg.action_class] = st
    state["updatedAt"] = now
    _save_state(cfg.state_file, state)
    return {
        "ok": True,
        "actionClass": cfg.action_class,
        "now": now,
        "safeModeActive": _safe_mode_active(state),
        "executionAffecting": cfg.execution_affecting,
        **out,
    }



def record(cfg: GuardConfig, result: str, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(cfg.state_file)
    st = state["actions"].get(cfg.action_class) or _default_action_state()
    _normalize(st, cfg, now)

    before = st["state"]

    if result == "success":
        st["successes"].append(now)
        st["lastResult"] = "success"
        if st["state"] == "HALF_OPEN":
            st["state"] = "CLOSED"
            st["halfOpenProbeActive"] = False
    else:
        st["failures"].append(now)
        st["lastResult"] = "failure"
        if st["state"] == "HALF_OPEN":
            _set_open(st, now, cfg, "half_open_probe_failure")
        else:
            threshold_reason = _threshold_open_reason(st, cfg, now)
            if threshold_reason:
                _set_open(st, now, cfg, threshold_reason)

    state["actions"][cfg.action_class] = st
    state["updatedAt"] = now
    _save_state(cfg.state_file, state)

    return {
        "ok": True,
        "actionClass": cfg.action_class,
        "now": now,
        "result": result,
        "stateBefore": before,
        "stateAfter": st["state"],
        "openUntil": st["openUntil"],
        "cooldownUntil": st["cooldownUntil"],
        "safeModeActive": _safe_mode_active(state),
        **_summary(st, cfg, now),
    }



def reset(cfg: GuardConfig) -> dict:
    state = _load_state(cfg.state_file)
    state["actions"][cfg.action_class] = _default_action_state()
    state["updatedAt"] = int(time.time())
    _save_state(cfg.state_file, state)
    return {"ok": True, "actionClass": cfg.action_class, "reset": True}



def set_safe_mode(state_file: str, active: bool, reason: str | None, ts: int | None) -> dict:
    now = _now(ts)
    state = _load_state(state_file)
    state["safeMode"] = {
        "active": bool(active),
        "reason": reason,
        "updatedAt": now,
    }
    state["updatedAt"] = now
    _save_state(state_file, state)
    return {
        "ok": True,
        "safeModeActive": bool(active),
        "reason": reason,
        "updatedAt": now,
    }



def _parse_bool_token(raw: str | None) -> bool:
    v = str(raw or "").strip().lower()
    if v in {"1", "true", "yes", "on"}:
        return True
    if v in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"invalid boolean token: {raw}")



def _resolve_execution_affecting(mode: str, action_class: str) -> bool:
    m = str(mode or "auto").strip().lower()
    if m == "true":
        return True
    if m == "false":
        return False
    return action_class in EXECUTION_AFFECTING_CLASSES



def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Recovery breaker engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--action-class", required=True)
        sp.add_argument("--state-file", required=True)
        sp.add_argument("--cooldown-sec", type=int, default=0)
        sp.add_argument("--retry-budget", type=int, default=2)
        sp.add_argument("--open-sec", type=int, default=DEFAULT_OPEN_SEC)
        sp.add_argument("--failure-threshold", type=int, default=2)
        sp.add_argument("--failure-window-sec", type=int, default=DEFAULT_FAILURE_WINDOW_SEC)
        sp.add_argument("--attempt-threshold", type=int, default=3)
        sp.add_argument("--attempt-window-sec", type=int, default=DEFAULT_ATTEMPT_WINDOW_SEC)
        sp.add_argument("--min-success-rate", type=float, default=0.5)
        sp.add_argument("--execution-affecting", choices=["auto", "true", "false"], default="auto")
        sp.add_argument("--now", type=int, default=None)

    sp_decide = sub.add_parser("decide")
    add_common(sp_decide)

    sp_record = sub.add_parser("record")
    add_common(sp_record)
    sp_record.add_argument("--result", choices=["success", "failure"], required=True)

    sp_status = sub.add_parser("status")
    add_common(sp_status)

    sp_reset = sub.add_parser("reset")
    add_common(sp_reset)

    sp_safe = sub.add_parser("set-safe-mode")
    sp_safe.add_argument("--state-file", required=True)
    sp_safe.add_argument("--active", required=True)
    sp_safe.add_argument("--reason", default=None)
    sp_safe.add_argument("--now", type=int, default=None)

    return p.parse_args()



def _cfg_from_args(args: argparse.Namespace) -> GuardConfig:
    action_class = str(args.action_class)
    return GuardConfig(
        action_class=action_class,
        state_file=str(args.state_file),
        cooldown_sec=max(0, int(args.cooldown_sec)),
        retry_budget=max(1, int(args.retry_budget)),
        open_sec=max(1, int(args.open_sec)),
        failure_threshold=max(1, int(args.failure_threshold)),
        failure_window_sec=max(1, int(args.failure_window_sec)),
        attempt_threshold=max(1, int(args.attempt_threshold)),
        attempt_window_sec=max(1, int(args.attempt_window_sec)),
        min_success_rate=max(0.0, min(1.0, float(args.min_success_rate))),
        execution_affecting=_resolve_execution_affecting(str(args.execution_affecting), action_class),
    )



def main() -> int:
    args = parse_args()

    if args.cmd == "set-safe-mode":
        out = set_safe_mode(
            state_file=str(args.state_file),
            active=_parse_bool_token(args.active),
            reason=args.reason,
            ts=args.now,
        )
        print(json.dumps(out))
        return 0

    cfg = _cfg_from_args(args)

    if args.cmd == "decide":
        out = decide(cfg, args.now)
    elif args.cmd == "record":
        out = record(cfg, args.result, args.now)
    elif args.cmd == "status":
        out = _status(cfg, args.now)
    elif args.cmd == "reset":
        out = reset(cfg)
    else:
        raise AssertionError("unreachable")

    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""HTML rendering functions — pure functions that take data and return strings."""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone
from typing import Any

from . import config as C
from . import queries as Q


def _render_latest_runs_card_html(
    runs: list[dict[str, Any]], *, title: str = "Latest runs", show_task: bool = True
) -> str:
    if not runs:
        body = "No worker run history found for this scope."
    else:
        lines: list[str] = []
        for r in runs:
            task_txt = ""
            if show_task:
                tid = r.get("taskId")
                task_txt = f"task=T{tid} | " if isinstance(tid, int) and tid >= 0 else "task=n/a | "
            outcome_raw = str(r.get("outcome") or "unknown")
            outcome = outcome_raw.lower()
            reason = str(r.get("blocker") or r.get("reason") or "").strip()
            outcome_txt = f"{outcome_raw} ({reason})" if reason else outcome_raw
            exec_txt = str(r.get("execId") or "n/a")
            run_txt = str(r.get("runId") or "n/a")
            line_txt = (
                f"execId={exec_txt} | {task_txt}runId={run_txt} | start={r.get('startedAtIso')} | "
                f"end={r.get('endedAtIso')} | dur={r.get('durationText')} | outcome={outcome_txt}"
            )
            esc_line = html.escape(line_txt)
            if outcome in {"done", "blocked"}:
                lines.append(f"<span class='bad'>🔴 {esc_line}</span>")
            else:
                lines.append(esc_line)
        body = "<br>".join(lines)

    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        f"<div class='label'>{html.escape(title)}</div>"
        f"<div class='val ctx'>{body}</div>"
        "</div>"
    )

def _render_worker_kicks_card_html(
    kicks: list[dict[str, Any]], *, title: str = "Latest kick attempts", show_task_hint: bool = False
) -> str:
    if not kicks:
        body = "No worker kick telemetry found yet."
    else:
        lines: list[str] = []
        for row in kicks:
            outcome = str(row.get("outcome") or "error")
            reason = str(row.get("reason") or "").strip()
            outcome_txt = f"{outcome} ({reason})" if reason else outcome
            idx = row.get("kickIndex")
            total = row.get("kicksPlanned")
            idx_txt = ""
            if isinstance(idx, int) and isinstance(total, int) and total > 0:
                idx_txt = f" | idx={idx}/{total}"
            active_paths = row.get("activeLanePaths") if isinstance(row.get("activeLanePaths"), list) else []
            lane_txt = ",".join(str(x) for x in active_paths[:4])
            if len(active_paths) > 4:
                lane_txt += ",..."
            lines.append(
                f"{row.get('tsIso')} | outcome={outcome_txt}{idx_txt} | dur={row.get('durationText')} | "
                f"lanes={row.get('activeLanes')}/{row.get('targetLanes')} missing={row.get('missingLanes')} "
                f"freshHb={row.get('freshHeartbeatLanes')} force={row.get('forceKick')}" +
                (f" | active={lane_txt}" if lane_txt else "")
            )
        body = "\n".join(lines)

    muted = "Telemetry source: data/worker_kick/outcomes.jsonl"
    if show_task_hint:
        muted = "Filtered by lane snapshot for this task. " + muted

    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        f"<div class='label'>{html.escape(title)}</div>"
        f"<div class='val ctx'>{html.escape(body)}</div>"
        f"<div class='muted' style='margin-top:6px'>{html.escape(muted)}</div>"
        "</div>"
    )

def _render_task_gate_strip_html() -> str:
    safe_mode_obj = Q._read_json_obj(C.SAFE_MODE_STATE)
    if isinstance(safe_mode_obj, dict):
        safe_level = str(safe_mode_obj.get("level") or "").strip().upper() or "UNKNOWN"
        safe_active = bool(safe_mode_obj.get("safeMode")) if "safeMode" in safe_mode_obj else safe_level not in {"", "CLEAR"}
        safe_has_data = True
    else:
        safe_level = "unknown"
        safe_active = False
        safe_has_data = False

    force_obj = Q._read_json_obj(C.WORKER_ENVELOPE_GUARD_STATE)
    force_obj = force_obj if isinstance(force_obj, dict) else {}
    force_has_data = bool(force_obj)
    force_reason = str(force_obj.get("forceKickReason") or "none").strip()
    force_until_ms = C._safe_int(force_obj.get("forceKickUntilMs"))
    now_ms = int(time.time() * 1000)
    force_active = bool(force_until_ms and force_until_ms > now_ms)

    if force_until_ms:
        force_until_iso = C._format_ts_ms(force_until_ms)
        force_delta = C._format_ms_delta(force_until_ms - now_ms)
        until_txt = f"{force_until_iso} ({force_delta})"
    else:
        until_txt = "n/a"

    cadence_txt, cadence_cls = Q._worker_cadence_from_state()

    safe_mode_cls = "ok" if not safe_active else "bad"
    if not safe_has_data:
        safe_mode_cls = "muted"
    safe_mode_value = html.escape(f"{safe_level} ({'active' if safe_active else 'inactive'})")
    force_cls = "bad" if force_active else ("ok" if force_has_data else "muted")
    force_value = f"reason={html.escape(force_reason)} | until={html.escape(until_txt)}"

    return (
        "<div class='gate-strip' style='display:flex;gap:8px;flex-wrap:wrap;margin:0 0 8px 0'>"
        f"<div class='card' style='min-width:220px;flex:1'><div class='label'>Safe mode</div><div class='val {safe_mode_cls}'>{safe_mode_value}</div></div>"
        f"<div class='card' style='min-width:320px;flex:2'><div class='label'>forceKick</div><div class='val {force_cls}'>{force_value}</div></div>"
        f"<div class='card' style='min-width:260px;flex:1'><div class='label'>worker-kick cadence</div><div class='val {cadence_cls}'>" + html.escape(cadence_txt) + "</div></div>"
        "</div>"
    )

def _render_task_looping_detector_card(task_id: int, window_minutes: int = 15, min_cycles: int = 5) -> str:
    detection = Q._task_looping_detector(task_id, window_minutes=window_minutes, min_cycles=min_cycles)
    if not detection.get("isLooping"):
        return ""

    cycles = int(detection.get("cycles") or 0)
    reason = str(detection.get("firstSeenReason") or "selected+continue churn").strip()
    first_seen = C._format_ts_ms(detection.get("firstSeenMs"))
    reason_txt = html.escape(reason or "selected+continue churn")
    first_seen_txt = html.escape(first_seen)

    return (
        f"<div class='card' style='flex:1;min-width:360px;background:#fff7ed;border-color:#fdba74'>"
        f"<div class='label'>LOOPING detector</div>"
        f"<div class='val'><span style='background:#b45309;color:#fff;padding:2px 6px;border-radius:999px;font-size:11px;font-weight:700'>LOOPING</span>"
        f" <span class='muted'>(selected+continue churn)</span></div>"
        f"<div class='label' style='margin-top:6px'>Detected cycles</div>"
        f"<div class='val'>{cycles} / {detection.get('minCycles')} in last {window_minutes}m</div>"
        f"<div class='label' style='margin-top:6px'>Reason</div>"
        f"<div class='val ctx'>{reason_txt}</div>"
        f"<div class='label' style='margin-top:6px'>First seen</div>"
        f"<div class='val'>{first_seen_txt}</div>"
        f"</div>"
    )

def _render_time_progression_panel_html(progress: dict[str, Any]) -> str:
    window_start_ms = progress.get("windowStartMs")
    window_end_ms = progress.get("windowEndMs")
    task_start_ms = progress.get("taskStartMs")
    task_last_ms = progress.get("taskLastMs")
    task_status = str(progress.get("taskStatus") or "").strip().lower()
    terminal_transition_ms = progress.get("terminalTransitionMs")

    task_start_txt = html.escape(str(progress.get("taskStartIso") or "unknown"))
    task_last_txt = html.escape(str(progress.get("taskLastIso") or "unknown"))
    window_start_txt = html.escape(str(progress.get("windowStartIso") or "unknown"))
    window_end_txt = html.escape(str(progress.get("windowEndIso") or "unknown"))

    window_minutes = int(progress.get("windowMinutes") or 0)
    active_minutes = int(progress.get("activeMinutes") or 0)
    total_events = int(progress.get("totalEvents") or 0)

    if not isinstance(window_start_ms, int) or not isinstance(window_end_ms, int) or window_end_ms <= window_start_ms:
        return (
            "<div class='card' style='flex:1;min-width:420px'>"
            "<div class='label'>Time progression (minute scale)</div>"
            "<div class='val'>No timing evidence available yet for this task.</div>"
            "</div>"
        )

    raw_points = progress.get("minuteCounts") if isinstance(progress.get("minuteCounts"), list) else []
    points: list[tuple[int, int]] = []
    for item in raw_points:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        try:
            points.append((int(item[0]), int(item[1])))
        except Exception:
            continue

    sampled = False
    max_markers = 5000
    if len(points) > max_markers:
        sampled = True
        step = max(1, len(points) // max_markers)
        points = points[::step]

    window_span_ms = max(1, window_end_ms - window_start_ms)
    max_count = max((count for _, count in points), default=1)

    markers: list[str] = []
    for minute_ms, count in points:
        left_pct = ((minute_ms - window_start_ms) / window_span_ms) * 100.0
        left_pct = max(0.0, min(100.0, left_pct))
        bar_h = 8 + int((count / max_count) * 24)
        title_txt = html.escape(f"{C._format_ts_ms(minute_ms)} | minute_events={count}", quote=True)
        markers.append(
            f"<div title='{title_txt}' style='position:absolute;left:{left_pct:.4f}%;bottom:0;width:2px;height:{bar_h}px;background:#16a34a;opacity:0.92;transform:translateX(-1px);'></div>"
        )

    grid_lines: list[str] = []
    tick_labels: list[str] = []
    for idx, frac in enumerate((0.0, 0.25, 0.5, 0.75, 1.0)):
        pct = frac * 100.0
        tick_ms = int(window_start_ms + (window_span_ms * frac))
        tick_iso = C._format_ts_ms(tick_ms)
        try:
            dt = datetime.fromtimestamp(tick_ms / 1000, timezone.utc)
            tick_short = dt.strftime("%m-%d %H:%M")
        except Exception:
            tick_short = tick_iso

        title_txt = html.escape(tick_iso, quote=True)
        grid_lines.append(
            f"<div title='{title_txt}' style='position:absolute;left:{pct:.4f}%;top:0;bottom:0;width:1px;background:#dbe2ea;opacity:0.9;'></div>"
        )

        if idx == 0:
            pos_style = "left:0;transform:none;text-align:left;"
        elif idx == 4:
            pos_style = "right:0;transform:none;text-align:right;"
        else:
            pos_style = f"left:{pct:.4f}%;transform:translateX(-50%);text-align:center;"

        tick_labels.append(
            f"<div title='{title_txt}' style='position:absolute;{pos_style}top:0;white-space:nowrap;font-size:11px;color:#6b7280'>{html.escape(tick_short)}</div>"
        )

    show_terminal_marker = task_status in {"done", "blocked"} and isinstance(terminal_transition_ms, int)
    if show_terminal_marker:
        terminal_clamped_ms = max(window_start_ms, min(window_end_ms, int(terminal_transition_ms)))
        terminal_pct = ((terminal_clamped_ms - window_start_ms) / window_span_ms) * 100.0
        terminal_title = html.escape(C._format_ts_ms(int(terminal_transition_ms)), quote=True)
        last_line = f"<div title='terminal transition ({task_status}): {terminal_title}' style='position:absolute;left:{terminal_pct:.4f}%;top:0;bottom:0;width:2px;background:#ef4444;transform:translateX(-1px);z-index:3'></div>"
    else:
        last_line = ""

    if isinstance(task_start_ms, int) and window_start_ms <= task_start_ms <= window_end_ms:
        start_pct = ((task_start_ms - window_start_ms) / window_span_ms) * 100.0
        start_title = html.escape(C._format_ts_ms(task_start_ms), quote=True)
        start_line = f"<div title='task start: {start_title}' style='position:absolute;left:{start_pct:.4f}%;top:0;bottom:0;width:2px;background:#2563eb;transform:translateX(-1px);z-index:3'></div>"
    else:
        start_line = ""

    sampled_txt = "yes" if sampled else "no"
    return (
        "<div class='card' style='flex:1;min-width:420px'>"
        "<div class='label'>Time progression (minute scale)</div>"
        f"<div class='val'>task_start={task_start_txt}\nlast_update={task_last_txt}\nwindow_start={window_start_txt} window_end={window_end_txt}\nwindow_minutes={window_minutes} active_minutes={active_minutes} total_events={total_events} sampled={sampled_txt}</div>"
        "<div style='margin-top:8px'>"
        "<div style='position:relative;height:46px;border:1px solid #e5e7eb;border-radius:6px;background:#f8fafc'>"
        "<div style='position:absolute;left:0;right:0;bottom:0;height:1px;background:#cbd5e1'></div>"
        f"{''.join(grid_lines)}"
        f"{start_line}"
        f"{last_line}"
        f"{''.join(markers)}"
        "</div>"
        "<div style='position:relative;height:16px;margin-top:4px'>"
        f"{''.join(tick_labels)}"
        "</div>"
        "</div>"
        "<div class='muted' style='margin-top:6px'>Rolling window is clamped to 20..200 minutes. For done/blocked tasks, right edge is capped at +100 minutes after terminal timestamp.</div>"
        "<div class='muted' style='margin-top:4px'>Blue=task start marker (only when within visible window), red=terminal transition marker (done/blocked only). Gaps near the right edge mean recent inactivity.</div>"
        "<div class='muted' style='margin-top:4px'>Each green bar is one active minute from C.TASK_LOG (height reflects event count in that minute).</div>"
        "</div>"
    )

def _render_task_detail_page(task_id: int, payload: dict[str, Any], back_to: str = "/", *, active_tab: str = "overview") -> bytes:
    if payload.get("ok") is not True:
        msg = str(payload.get("error") or "task not found")
        return (
            "<!doctype html><html><head><meta charset='utf-8'><title>Task " +
            html.escape(str(task_id)) + "</title></head><body style='font-family:ui-sans-serif,system-ui;padding:16px'>"
            f"<h2>Task {html.escape(str(task_id))}</h2><div><a href='{html.escape(back_to)}'>← Back</a></div>"
            f"<p>{html.escape(msg)}</p></body></html>"
        ).encode("utf-8", errors="replace")

    task = payload.get("task", {}) if isinstance(payload.get("task"), dict) else {}
    status = C._normalize_status(payload.get("status"))
    assignee = str(payload.get("assignee") or "unassigned")
    reviewer = str(payload.get("reviewer") or "unassigned")
    consulted = str(payload.get("consulted") or "")
    informed = payload.get("informed") if isinstance(payload.get("informed"), list) else []
    informed_display = ", ".join(str(x) for x in informed if str(x).strip()) or "-"
    session = payload.get("session", {}) if isinstance(payload.get("session"), dict) else {}
    session_key = str(session.get("key") or "")
    session_file = str(session.get("file") or "")
    status_class = C._status_badge_class(status)
    current_stage = str(payload.get("currentStage") or "spawned")

    stage_badges = []
    for s in ("spawned", "working", "review", "done"):
        cls = "current-stage" if s == current_stage else ""
        mark = "●" if s == current_stage else "◯"
        stage_badges.append(f"<span class='stage-chip {cls}'>" + mark + " " + html.escape(s) + "</span>")

    timeline_items: list[str] = []
    for row in payload.get("stageTimeline", []) if isinstance(payload.get("stageTimeline"), list) else []:
        timeline_items.append(
            f"<li>{html.escape(str(row.get('ts') or 'n/a'))} | "
            f"{html.escape(str(row.get('fromStatus') or ''))} → {html.escape(str(row.get('toStatus') or ''))}"
            f" <span class='muted'>" + html.escape(str(row.get('message') or row.get('action') or '')) + "</span></li>"
        )
    if not timeline_items:
        timeline_items = ["<li class='muted'>No stage timeline yet.</li>"]

    log_items: list[str] = []
    rows = payload.get("taskLog", []) if isinstance(payload.get("taskLog"), list) else []
    tail_rows = rows[-14:] if len(rows) > 14 else rows
    for row in reversed(tail_rows):
        ts = str(row.get("ts") or row.get("tsMs") or "n/a")
        msg = str(row.get("message") or row.get("raw") or "")
        log_items.append(f"<li><span class='muted'>[{html.escape(ts)}]</span> {html.escape(msg)}</li>")
    if not log_items:
        log_items = ["<li class='muted'>No C.TASK_LOG entries yet.</li>"]

    dep_items: list[str] = []
    for dep in payload.get("dependencies", []) if isinstance(payload.get("dependencies"), list) else []:
        did = C._coerce_int(dep.get("id"))
        if did is None:
            continue
        dep_status = C._normalize_status(dep.get("status"))
        dep_items.append(
            f"<li><a href='/tasks/{did}'>T{did}</a> <span class='badge {C._status_badge_class(dep_status)}'>"
            f"{html.escape(dep_status)}</span> <span class='muted'>{html.escape(str(dep.get('title') or ''))}</span></li>"
        )
    if not dep_items:
        dep_items = ["<li class='muted'>No dependencies.</li>"]

    files = [f for f in (payload.get("files") or []) if str(f).strip()]
    files_rows = [f"<li>{html.escape(str(f))}</li>" for f in files]
    if not files_rows:
        files_rows = ["<li class='muted'>No files tracked.</li>"]

    breadcrumb_items = []
    tab_qs = f"?tab={html.escape(active_tab)}" if active_tab != "overview" else ""
    for i, bid in enumerate(payload.get("breadcrumbs", []) if isinstance(payload.get("breadcrumbs"), list) else []):
        if i:
            breadcrumb_items.append(" <span class='muted'>→</span> ")
        if i == len(payload.get("breadcrumbs", []) or []) - 1:
            breadcrumb_items.append(f"<b>T{bid}</b>")
        else:
            breadcrumb_items.append(f"<a href='/tasks/{bid}{tab_qs}'>T{bid}</a>")
    breadcrumbs_html = "".join(breadcrumb_items) or f"<b>T{task_id}</b>"

    tree_html = _render_task_tree_html(payload.get("subtaskTree", {}), task_id, preserve_tab="children")
    if not tree_html:
        tree_html = "<li class='muted'>No subtasks.</li>"

    review = payload.get("review", {}) if isinstance(payload.get("review"), dict) else {}
    review_pending = str(review.get("pending") or "n/a")
    review_notes_raw = review.get("notes") if isinstance(review.get("notes"), list) else []
    review_notes: list[str] = []
    for n in review_notes_raw:
        n = str(n or "").strip()
        if n:
            review_notes.append(f"<li>{html.escape(n)}</li>")
    if not review_notes:
        review_notes = ["<li class='muted'>No reviewer notes.</li>"]

    lane_lines = [f"<li>{html.escape(str(x))}</li>" for x in (payload.get("laneRuntime") or []) if str(x).strip()]
    if not lane_lines:
        lane_lines = ["<li class='muted'>No lane-runtime entries yet.</li>"]

    runs_card_html = _render_latest_runs_card_html(payload.get("runs", []) if isinstance(payload.get("runs"), list) else [], title=f"Latest runs (T{task_id})", show_task=False)
    kicks_card_html = _render_worker_kicks_card_html(payload.get("kicks", []) if isinstance(payload.get("kicks"), list) else [], title=f"Latest kick attempts (T{task_id})", show_task_hint=True)
    outcome_card_html = _task_outcome_scoreboard_card(task_id, window_minutes=60)

    # Build dispatch runs table
    dispatch_runs = payload.get("dispatchRuns", []) if isinstance(payload.get("dispatchRuns"), list) else []
    dispatch_rows: list[str] = []
    for i, dr in enumerate(dispatch_runs):
        sid = html.escape(str(dr.get("sessionId") or "")[:12])
        agent = html.escape(str(dr.get("agentId") or ""))
        phase = html.escape(str(dr.get("phase") or ""))
        started = html.escape(str(dr.get("startedAtIso") or "n/a"))
        dur = html.escape(str(dr.get("durationText") or "running..."))
        outcome = str(dr.get("outcome") or "running")
        exit_code = dr.get("exitCode")
        signal = dr.get("signal")
        outcome_extra = ""
        if exit_code is not None and exit_code != 0:
            outcome_extra = f" (exit {exit_code})"
        if signal:
            outcome_extra = f" ({signal})"
        outcome_cls = "done" if outcome == "success" else ("blocked" if outcome in ("nonzero_exit", "timeout_kill") else "pending")
        outcome_badge = f"<span class='badge {outcome_cls}'>{html.escape(outcome)}{html.escape(outcome_extra)}</span>"

        full_sid = str(dr.get("sessionId") or "")
        session_file_path = str(dr.get("sessionFile") or "")
        if dr.get("sessionFileExists") and session_file_path:
            view_url = "/api/session/view?sessionFile=" + quote(session_file_path, safe="")
            sess_link = f"<a href='{view_url}' target='_blank'>{sid}...</a>"
        else:
            sess_link = f"<span class='muted' title='Session file not found'>{sid}...</span>"

        row_style = "background:#f0fdf4;" if i == 0 and outcome == "success" else ""
        dispatch_rows.append(
            f"<tr style='{row_style}'><td>{sess_link}</td><td>{agent}</td><td>{phase}</td>"
            f"<td>{started}</td><td>{dur}</td><td>{outcome_badge}</td></tr>"
        )
    if not dispatch_rows:
        dispatch_rows = ["<tr><td colspan='6' class='muted'>No dispatch runs recorded yet.</td></tr>"]

    status_options = "".join(
        f"<option value='{html.escape(str(s))}'" + (" selected" if str(s) == status else "") + f">{html.escape(str(s))}</option>"
        for s in payload.get("allowedStatuses", C.ALLOWED_STATUS_LIST)
    )

    title_text = str(task.get("title") or f"Task {task_id}")
    description_text = html.escape(str(task.get("description") or "")).replace("\n", "<br>")
    prompt_text = html.escape(str(payload.get("prompt") or "")).replace("\n", "<br>")

    session_tail_data = json.dumps({"sessionKey": session_key, "sessionFile": session_file})

    if session_file:
        iframe_src = "/api/session/view?sessionFile=" + quote(session_file, safe="")
        session_frame = "<iframe src='" + iframe_src + "' style='margin-top:8px' id='sessionFrame'></iframe>"
    elif session_key:
        iframe_src = "/api/session/view?sessionKey=" + quote(session_key, safe="")
        session_frame = "<iframe src='" + iframe_src + "' style='margin-top:8px' id='sessionFrame'></iframe>"
    else:
        session_frame = "<div class='muted'>No active session mapping for this task.</div>"

    # --- Tab definitions ---
    tab_defs = [
        ("overview", "Overview"),
        ("children", "Children"),
        ("sessions", "Sessions"),
    ]
    if active_tab not in {t[0] for t in tab_defs}:
        active_tab = "overview"

    def _tab_btn(tab_key: str, label: str) -> str:
        active_cls = " active" if tab_key == active_tab else ""
        return f"<a class='detail-tab{active_cls}' href='/tasks/{task_id}?tab={tab_key}'>{html.escape(label)}</a>"

    tab_buttons = "".join(_tab_btn(k, l) for k, l in tab_defs)

    # --- Header card (always shown) ---
    header_card = "".join([
        f"<div class='header-info'><b>T{task_id}</b> <span class='badge {status_class}'>{html.escape(status)}</span> "
        f"<span class='muted'>{html.escape(str(payload.get('priority') or ''))}</span> "
        f"<span class='muted'>{html.escape(assignee)}</span></div>",
        f"<div class='header-title'>{html.escape(title_text)}</div>",
        f"<div class='header-breadcrumbs muted'>{breadcrumbs_html}</div>",
    ])

    # --- Tab content: Overview ---
    overview_content = "".join([
        "<div class='grid'>",

        "<section class='panel'><div class='label'>Header</div>",
        f"<div>Task ID: T{task_id}</div>",
        f"<div>Status: <span class='badge {status_class}'>{html.escape(status)}</span></div>",
        f"<div>Current Stage: {html.escape(current_stage)}</div>",
        f"<div>Priority: {html.escape(str(payload.get('priority') or 'n/a'))}</div>",
        f"<div>Assignee: {html.escape(assignee)}</div>",
        f"<div>Reviewer: {html.escape(reviewer)}</div>",
        f"<div>Consulted: {html.escape(consulted or '-')}</div>",
        f"<div>Informed: {html.escape(informed_display)}</div>",
        f"<div>Created: {html.escape(str(payload.get('createdAt') or 'n/a'))}</div>",
        f"<div>Updated: {html.escape(str(payload.get('updatedAt') or 'n/a'))}</div>",
        "</section>",

        "<section class='panel'><div class='label'>Progress & Stage</div>",
        "<div class='stage-line'>" + "".join(stage_badges) + "</div>",
        "<ul>" + "".join(timeline_items) + "</ul>",
        "</section>",

        "<section class='panel'><div class='label'>Live Activity</div>",
        f"<div>Session status: <b>{'active' if session.get('active') else 'inactive'}</b> <span class='muted'>({html.escape(str(session.get('activeText') or ''))})</span></div>",
        f"<div class='muted'>Session source: {html.escape(str(session.get('source') or ''))}</div>",
        "<div class='label' style='margin-top:8px'>Latest C.TASK_LOG entries</div>",
        "<ul id='taskLogText'>", "".join(log_items), "</ul>",
        "<div class='label' style='margin-top:8px'>Live tail (poll every 5s)</div>",
        "<pre id='liveTail'>No live session output yet.</pre>",
        "<div id='tailMeta' class='muted' style='margin-top:4px'></div>",
        "</section>",

        "<section class='panel'><div class='label'>Description & Context</div>",
        "<div>" + description_text + "</div>",
        "<div class='label' style='margin-top:8px'>Original prompt</div>",
        "<div class='muted'>" + prompt_text + "</div>",
        "<div class='label' style='margin-top:8px'>Files modified</div>",
        "<ul>" + "".join(files_rows) + "</ul>",
        "</section>",

        "<section class='panel'><div class='label'>Status Controls</div>",
        "<div class='card-block'><select id='statusSelect'>" + status_options + "</select><button id='setStatusBtn'>Update status</button></div>",
        "<div class='label' style='margin-top:8px'>Note / Re-spawn</div>",
        "<textarea id='note' rows='3' style='width:100%;resize:vertical' placeholder='Add note for task log or respawn reason'></textarea>",
        "<div class='card-block' style='margin-top:8px'><button id='addNoteBtn'>Add note</button><button id='respawnBtn'>Re-spawn</button><button id='refreshBtn'>Reload</button></div>",
        f"<div class='label' style='margin-top:8px'>Review pending</div><div class='muted'>{html.escape(review_pending)}</div>",
        "<ul>" + "".join(review_notes) + "</ul>",
        "<div id='statusMsg' class='muted' style='margin-top:6px'></div>",
        "</section>",
        "</div>",
    ])

    # --- Tab content: Children ---
    parent_id = payload.get("parentTaskId")
    parent_link = ""
    if parent_id is not None:
        parent_link = f"<div style='margin-bottom:8px'><a href='/tasks/{parent_id}?tab=children' style='color:#2563eb;text-decoration:none;font-size:13px'>&#8593; Parent: T{parent_id}</a></div>"
    children_content = "".join([
        "<div style='padding:12px'>",
        parent_link,
        "<section class='panel' style='max-width:900px'>",
        "<div class='label'>Subtask Tree</div>",
        "<ul class='tree'>" + tree_html + "</ul>",
        "<div class='label' style='margin-top:12px'>Dependency links</div>",
        "<ul>" + "".join(dep_items) + "</ul>",
        "</section>",
        "</div>",
    ])

    # --- Tab content: Sessions ---
    sessions_content = "".join([
        "<div style='padding:12px'>",
        "<section class='panel'>",
        "<div class='label'>Dispatch Runs & Sessions</div>",
        f"<div class='muted'>Showing {len(dispatch_runs)} dispatch run(s) from lifecycle. Session source: {html.escape(str(session.get('source') or ''))}</div>",
        "<table style='width:100%;border-collapse:collapse;font-size:12px;margin-top:8px'>",
        "<thead><tr style='border-bottom:2px solid var(--line);text-align:left'>",
        "<th style='padding:4px'>Session</th><th style='padding:4px'>Agent</th><th style='padding:4px'>Phase</th>",
        "<th style='padding:4px'>Started</th><th style='padding:4px'>Duration</th><th style='padding:4px'>Outcome</th></tr></thead>",
        "<tbody>", "".join(dispatch_rows), "</tbody></table>",
        "</section>",
        "<section class='panel' style='margin-top:10px'>",
        "<div class='label'>Live session tail</div>",
        session_frame,
        "<div class='label' style='margin-top:8px'>Lane runtime entries</div><ul>" + "".join(lane_lines) + "</ul>",
        "<div style='margin-top:8px'>" + outcome_card_html + "</div>",
        "<div style='margin-top:8px'>" + runs_card_html + "</div>",
        "<div style='margin-top:8px'>" + kicks_card_html + "</div>",
        "</section>",
        "</div>",
    ])

    tab_contents = {
        "overview": overview_content,
        "children": children_content,
        "sessions": sessions_content,
    }

    html_parts: list[str] = [
        "<!doctype html><html><head><meta charset='utf-8'><title>Task detail</title>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        "<style>",
        ":root{--line:#e5e7eb;--muted:#6b7280;--bg:#f8fafc;--card:#fff}",
        "html,body{margin:0;height:100%;font-family:ui-sans-serif,system-ui;color:#111827;background:var(--bg);}",
        ".topbar{padding:10px 12px;background:#fff;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}",
        ".header-card{padding:10px 12px;background:#fff;border-bottom:1px solid var(--line)}",
        ".header-info{font-size:14px;margin-bottom:2px}",
        ".header-title{font-size:16px;font-weight:600;margin-bottom:2px}",
        ".header-breadcrumbs{font-size:12px}",
        ".detail-tabs{display:flex;gap:0;background:#fff;border-bottom:1px solid var(--line);padding:0 12px}",
        ".detail-tab{padding:10px 16px;font-size:13px;font-weight:600;color:var(--muted);text-decoration:none;border-bottom:2px solid transparent;cursor:pointer}",
        ".detail-tab:hover{color:#111827;background:#f9fafb}",
        ".detail-tab.active{color:#111827;border-bottom-color:#2563eb}",
        ".grid{padding:12px;display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:10px;}",
        ".panel{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;min-height:60px}",
        ".label{font-size:12px;text-transform:uppercase;color:#4b5563;letter-spacing:.4px;font-weight:700;margin:0 0 6px 0}",
        ".badge{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;color:#fff}",
        ".badge.done{background:#10b981}.badge.inprogress{background:#3b82f6}.badge.blocked{background:#ef4444}",
        ".badge.pending{background:#6b7280}.badge.stuck{background:#a855f7}.badge.review{background:#f59e0b;color:#111827}",
        ".muted{color:var(--muted);font-size:12px}",
        ".tree,.tree ul{list-style:none;padding-left:16px;margin:0}",
        ".tree-node{margin:4px 0}.tree-node.current a{font-weight:700}",
        "#liveTail,#taskLogText{background:#0f172a;color:#d1fae5;border:1px solid #334155;border-radius:8px;padding:6px;max-height:220px;overflow:auto;white-space:pre-wrap;word-break:break-word}",
        ".stage-line{display:flex;gap:6px;flex-wrap:wrap}",
        ".stage-chip{border:1px solid #cbd5e1;border-radius:999px;padding:2px 8px;font-size:11px}",
        ".stage-chip.current-stage{color:#2563eb;border-color:#2563eb;font-weight:700}",
        "table td,table th{padding:4px 6px;border-bottom:1px solid var(--line)}",
        "table a{color:#2563eb;text-decoration:none} table a:hover{text-decoration:underline}",
        "button,select,textarea{font:inherit;border:1px solid var(--line);border-radius:8px;padding:6px 8px}",
        "button{cursor:pointer;background:#fff}",
        "iframe{width:100%;height:260px;border:1px solid var(--line);border-radius:8px}",
        ".card-block{display:flex;gap:8px;flex-wrap:wrap}",
        "ul{padding-left:18px;margin:4px 0}",
        "</style></head><body>",
        # Top bar with back link
        "<div class='topbar'>",
        "  <a href='", html.escape(back_to), "'>← Back to dashboard</a>",
        "</div>",
        # Header card (always shown, updates with task)
        "<div class='header-card' id='headerCard'>",
        header_card,
        "</div>",
        # Tab bar
        "<div class='detail-tabs'>",
        tab_buttons,
        "</div>",
        # Tab content
        "<div id='tabContent'>",
        tab_contents.get(active_tab, overview_content),
        "</div>",
        "<script>",
        "const taskId = " + str(task_id) + ";",
        "const tailState = " + session_tail_data + ";",
        "function tokenFromStore(){try{return localStorage.getItem('taskdash.token')||'';}catch(e){return ''}}",
        "function headersWithAuth(){const h={'Content-Type':'application/json'}; const t=tokenFromStore(); if(t){h['X-Auth-Token']=t;} return h;}",
        "function statusMsg(t,ok){const el=document.getElementById('statusMsg'); if(!el) return; el.textContent=String(t||''); el.style.color = ok ? '#047857':'#b91c1c';}",
        "async function apiPost(url, body){ const r = await fetch(url,{method:'POST',headers:headersWithAuth(),body:JSON.stringify(body||{})}); const j=await r.json().catch(()=>({error:'bad response'})); if(!r.ok) throw new Error(j.error||('HTTP '+r.status)); return j; }",
        "const sbtn=document.getElementById('setStatusBtn');if(sbtn)sbtn.onclick = async ()=>{ try{ const s=document.getElementById('statusSelect').value; await apiPost('/api/task/' + taskId + '/status', {status:s}); statusMsg('Status updated',true); setTimeout(()=>location.reload(),500);}catch(e){statusMsg(e.message || e,false);} };",
        "const nbtn=document.getElementById('addNoteBtn');if(nbtn)nbtn.onclick = async ()=>{ const note=(document.getElementById('note').value||'').trim(); if(!note){statusMsg('Note empty',false);return;} try{await apiPost('/api/task/' + taskId + '/note', {note:note}); statusMsg('Note added',true); setTimeout(()=>location.reload(),500);}catch(e){statusMsg(e.message || e,false);} };",
        "const rbtn=document.getElementById('respawnBtn');if(rbtn)rbtn.onclick = async ()=>{ const note=(document.getElementById('note').value||'').trim(); if(!confirm('Re-spawn this task?')) return; try{await apiPost('/api/task/' + taskId + '/respawn', {note}); statusMsg('Task re-spawned',true); setTimeout(()=>location.reload(),500);}catch(e){statusMsg(e.message || e,false);} };",
        "const refbtn=document.getElementById('refreshBtn');if(refbtn)refbtn.onclick = ()=>location.reload();",
        "const tailEl = document.getElementById('liveTail');",
        "const tailMeta = document.getElementById('tailMeta');",
        "let tailOffset=0, liveBuf='';",
        "async function refreshTail(){ const sk=tailState.sessionKey||''; const sf=tailState.sessionFile||''; if(!tailEl || (!sk && !sf)){ if(tailMeta)tailMeta.textContent='No session mapping found for live tail.'; return; } const q= sf ? ('sessionFile='+encodeURIComponent(sf)) : ('sessionKey='+encodeURIComponent(sk)); try{ const r=await fetch('/api/session/tail?'+q+'&offset='+tailOffset+'&limit=131072',{cache:'no-store'}); const j=await r.json().catch(()=>({})); if(!r.ok){ if(tailMeta) tailMeta.textContent='tail error'; return;} if(j.chunk){ liveBuf += j.chunk; tailEl.textContent = liveBuf || 'No data yet'; tailEl.scrollTop = tailEl.scrollHeight; } tailOffset = Number(j.nextOffset||tailOffset); if(tailMeta) tailMeta.textContent='offset='+tailOffset+' file='+String(j.fileSize||0)+' updated='+String(j.updatedAt||''); }catch(e){ if(tailMeta) tailMeta.textContent='tail fetch failed'; }}",
        "if(tailEl){refreshTail(); setInterval(refreshTail,5000);}",
        "</script></body></html>",
    ]

    return "".join(html_parts).encode("utf-8", errors="replace")

def _render_task_tree_html(node: dict[str, Any], current_task_id: int, *, preserve_tab: str = "") -> str:
    tid = C._coerce_int(node.get("id"))
    if tid is None:
        return ""
    st = C._normalize_status(node.get("status"))
    cls = " current" if tid == current_task_id else ""
    title = html.escape(str(node.get("title") or ""))
    tab_qs = f"?tab={html.escape(preserve_tab)}" if preserve_tab else ""
    out = [
        f"<li class='tree-node{cls}'>",
        f"<a href='/tasks/{tid}{tab_qs}'>T{tid}</a> <span class='badge {C._status_badge_class(st)}'>{html.escape(st)}</span> <span class='muted'>",
        html.escape(title),
        "</span>",
    ]
    children = node.get("children")
    if isinstance(children, list) and children:
        out.append("<ul class='tree-sub'>")
        for child in children:
            if isinstance(child, dict):
                out.append(_render_task_tree_html(child, current_task_id, preserve_tab=preserve_tab))
        out.append("</ul>")
    out.append("</li>")
    return "".join(out)

def _render_child_lane_matrix_html(task_id: int, child_ids: list[int], tasks_payload: dict[str, Any] | None = None) -> str:
    if tasks_payload is None:
        tasks_payload = Q.load_tasks()

    if not child_ids:
        return "<div class='card' style='flex:1;min-width:420px'><div class='label'>Parent child-lane matrix</div><div class='val'>No split child lanes found.</div></div>"

    mapped_ids, mapped_count, has_spawn = Q._child_map_info(task_id)

    rows: list[str] = []
    for cid in child_ids:
        cid = int(cid)
        status = Q._task_status_from_record(cid, tasks_payload) or "unknown"

        session_key, _ = Q._agent_map_session(cid)
        if not session_key:
            sk, _ = Q._latest_task_session_from_run_map(cid)
            if sk:
                session_key = sk
        session_txt = html.escape(session_key or "(unassigned)")

        envelope_runs = Q._latest_runs(limit=1, task_id=cid)
        if envelope_runs:
            run = envelope_runs[0]
            outcome = str(run.get("outcome") or "unknown")
            reason = str(run.get("reason") or run.get("blocker") or "").strip()
            env_bits = [f"runId={run.get('runId')}", f"status={outcome}", f"at={run.get('endedAtIso')}"]
            if reason:
                env_bits.append(f"reason={reason}")
            envelope_txt = " | ".join(env_bits)
        else:
            envelope_txt = "(no envelope yet)"

        log_txt = Q._task_log_excerpt(cid, max_lines=120, max_chars=180)

        if has_spawn and mapped_ids:
            mapped_txt = str(mapped_count) if cid in mapped_ids else "0"
        elif has_spawn:
            mapped_txt = str(mapped_count)
        else:
            mapped_txt = "n/a"

        rows.append(
            "<tr>"
            f"<td><a href='/tasks/{cid}'>T{cid}</a></td>"
            f"<td>{_truncate_for_matrix(status)}</td>"
            f"<td>{session_txt}</td>"
            f"<td>{_truncate_for_matrix(envelope_txt, 180)}</td>"
            f"<td>{_truncate_for_matrix(log_txt, 220)}</td>"
            f"<td style='text-align:right'>{_truncate_for_matrix(mapped_txt, 40)}</td>"
            "</tr>"
        )

    return (
        "<div class='card' style='flex:1;min-width:420px'><div class='label'>Parent child-lane matrix</div>"
        "<div class='val' style='overflow:auto'><table style='border-collapse:collapse;width:100%;font-size:12px;min-width:640px'>"
        "<thead><tr><th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Child</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Status</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Session assignment</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Last envelope</th>"
        "<th style='text-align:left;padding:4px 6px;border-bottom:1px solid #e5e7eb'>Last task log</th>"
        "<th style='text-align:right;padding:4px 6px;border-bottom:1px solid #e5e7eb'>mappedCount</th></tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table></div></div>"
    )

def _render_acceptance_checklist_html(task_id: int, items: list[dict[str, Any]]) -> str:
    if not items:
        return ("<div class='card'><div class='label'>Acceptance checklist (parent task)</div>"
                "<div class='val muted'>No checklist items available.</div></div>")

    li: list[str] = []
    for item in items:
        status = str(item.get("status") or "fail").lower()
        cls = "ok" if status == "pass" else "bad"
        glyph = "✅" if status == "pass" else "❌"
        li.append(
            f"<li class='{cls}'>"
            f"{glyph} <b>{html.escape(str(item.get('label') or ''))}</b>: "
            f"{html.escape(str(item.get('details') or ''))}"
            "</li>"
        )

    return (f"<div class='card'><div class='label'>Acceptance checklist for T{task_id}</div>"
            "<ul style='margin:6px 0 0 18px;padding:0'>"
            + ''.join(li)
            + "</ul></div>")

def _task_outcome_scoreboard_card(task_id: int, window_minutes: int = 60) -> str:
    """Render compact scoreboard card HTML for the given task."""
    scoreboard = Q._task_outcome_scoreboard(task_id, window_minutes=window_minutes)
    counts = scoreboard.get("counts") if isinstance(scoreboard.get("counts"), dict) else {}
    top_reasons = scoreboard.get("topReasons") if isinstance(scoreboard.get("topReasons"), list) else []

    top_lines: list[str] = []
    for item in top_reasons:
        if not isinstance(item, dict):
            continue
        reason = str(item.get("reason") or "").strip()
        count = item.get("count")
        top_lines.append(f"{reason}: {count}")

    top_txt = html.escape("\n".join(top_lines) or "none")
    sc_summary_txt = html.escape(
        f"window={window_minutes}m total={scoreboard.get('total',0)} | "
        f"done={counts.get('done',0)} blocked={counts.get('blocked',0)} "
        f"continue={counts.get('continue',0)} runtime_error={counts.get('runtime_error',0)}"
    )

    return (
        f"<div class='card' style='flex:1;min-width:360px'><div class='label'>Run outcomes (last {window_minutes}m)</div>"
        f"<div class='val ctx'>{sc_summary_txt}</div>"
        f"<div class='label' style='margin-top:6px'>Top blocker reasons</div>"
        f"<div class='val ctx'>{top_txt}</div></div>"
    )

def _truncate_for_matrix(value: Any, max_chars: int = 220) -> str:
    text = str(value or "")
    if max_chars > 0 and len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return html.escape(text)

def _parse_task_envelope_from_summary(summary: str) -> dict[str, Any] | None:
    txt = str(summary or "")
    m = re.search(r"TASK_ENVELOPE:\s*(\{.*\})", txt, re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(1))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None

def _parse_selected_task_id_from_summary(summary: str) -> int | None:
    txt = str(summary or "")
    m = re.search(r"SELECTED_TASK:\s*T(\d+)", txt)
    if not m:
        return None
    try:
        return int(m.group(1))
    except Exception:
        return None


HTML = """<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Taskmaster Dashboard</title>
  <style>
    body { font-family: ui-sans-serif, system-ui, -apple-system; margin: 18px; }
    .row { display:flex; gap:14px; flex-wrap:wrap; align-items:stretch; }
    .card { border:1px solid #ddd; border-radius:10px; padding:12px 14px; }
    .k { font-size: 12px; color:#666; }
    .v { font-size: 22px; font-weight: 650; }
    table { border-collapse: collapse; width: 100%; margin-top: 14px; }
    th, td { border-bottom:1px solid #eee; padding:8px 6px; text-align:left; font-size: 13px; vertical-align:top; }
    th { position: sticky; top: 0; background: #fff; }
    .badge { display:inline-block; padding:2px 8px; border-radius:999px; border:1px solid #ddd; font-size: 12px; }
    .done { background:#ecfdf5; border-color:#a7f3d0; }
    .blocked { background:#fff1f2; border-color:#fecdd3; }
    .inprogress { background:#eff6ff; border-color:#bfdbfe; }
    .pending { background:#fafafa; }
    .stuck { background:#fff7ed; border-color:#fdba74; }
    .review { background:#fefce8; border-color:#fde047; }
    .changes-requested { background:#fdf2f8; border-color:#f9a8d4; }
    .backlog { background:#f5f5f5; border-color:#d4d4d4; }
    pre { white-space: pre-wrap; background:#fafafa; border:1px solid #eee; padding:10px; border-radius:10px; }
    input[type=password], input[type=text], textarea, select { width: 100%; box-sizing: border-box; padding: 6px 8px; border-radius: 8px; border:1px solid #ddd; }
    textarea { min-height: 54px; }
    button { padding: 6px 10px; border-radius: 8px; border: 1px solid #ddd; background: #fff; cursor:pointer; }
    button.primary { background: #111827; border-color:#111827; color:#fff; }
    .controls { display:flex; gap:8px; align-items:center; }
    .muted { color:#6b7280; font-size:12px; }
    .toast { position: fixed; right: 18px; bottom: 18px; border:1px solid #ddd; background:#fff; padding: 10px 12px; border-radius: 10px; max-width: 420px; box-shadow: 0 6px 18px rgba(0,0,0,.08); display:none; }

    .tabs { display:flex; gap:8px; flex-wrap:wrap; margin: 10px 0 14px; }
    .tabbtn { padding: 6px 10px; border-radius: 999px; border:1px solid #ddd; background:#fff; font-size: 13px; cursor:pointer; }
    .tabbtn.active { background:#111827; border-color:#111827; color:#fff; }
    .tab { display:none; }
    .tab.active { display:block; }

    .sev-critical { background:#fef2f2; color:#991b1b; border-color:#fca5a5; font-weight:700; }
    .sev-error { background:#fff1f2; color:#be123c; border-color:#fecdd3; }
    .sev-warning { background:#fffbeb; color:#92400e; border-color:#fde68a; }
    .sev-info { background:#eff6ff; color:#1e40af; border-color:#bfdbfe; }
    .inc-detail-toggle { cursor:pointer; color:#2563eb; text-decoration:underline; font-size:12px; }
    .inc-detail-box { display:none; margin-top:6px; background:#fafafa; border:1px solid #eee; border-radius:6px; padding:8px; font-size:12px; white-space:pre-wrap; word-break:break-word; max-height:200px; overflow:auto; }

    .memory-meta { margin: 4px 0 8px; color: #6b7280; font-size: 12px; }
    .memory-result-card {
      border: 1px solid #e5e7eb;
      border-radius: 8px;
      padding: 8px 10px;
      margin-bottom: 8px;
      background: #fff;
    }
    .memory-result-head { display:flex; justify-content:space-between; align-items:center; gap:8px; }
    .memory-result-path {
      color: #111827;
      font-weight: 600;
      text-decoration: none;
      word-break: break-word;
    }
    .memory-result-path:hover { text-decoration: underline; }
    .memory-result-meta { display:flex; gap:6px; align-items:center; flex-wrap:wrap; margin-top: 4px; }
    .memory-result-score {
      height: 8px;
      border-radius: 999px;
      background: #e5e7eb;
      overflow: hidden;
      flex: 1;
      min-width: 120px;
    }
    .memory-result-score-fill { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #22c55e, #84cc16); }
    .memory-score-label {
      font-size: 11px;
      min-width: 46px;
      text-align: right;
      color: #4b5563;
    }
    .memory-category {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      border: 1px solid #d1d5db;
      background: #f9fafb;
    }
    .memory-category.daily { color: #1d4ed8; border-color: #bfdbfe; background: #eff6ff; }
    .memory-category.core { color: #047857; border-color: #a7f3d0; background: #ecfdf5; }
    .memory-category.specialized { color: #92400e; border-color: #fde68a; background: #fffbeb; }
    .memory-snippet {
      margin-top: 6px;
      background: #fafafa;
      border: 1px solid #eef2f7;
      border-radius: 6px;
      padding: 6px;
      font-size: 12px;
      line-height: 1.35;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .memory-snippet mark {
      background: #facc15;
      color: inherit;
      border-radius: 2px;
      padding: 0 2px;
    }
  </style>
</head>
<body>
  <h2>Taskmaster Dashboard</h2>

  <div class="tabs">
    <button id="tabbtn-overview" class="tabbtn" onclick="setTab('overview')">Overview</button>
    <button id="tabbtn-workstreams" class="tabbtn" onclick="setTab('workstreams')">Workstreams</button>
    <button id="tabbtn-tasks" class="tabbtn" onclick="setTab('tasks')">Tasks</button>
    <button id="tabbtn-activity" class="tabbtn" onclick="setTab('activity')">Activity</button>
    <button id="tabbtn-automations" class="tabbtn" onclick="setTab('automations')">Automations</button>
    <button id="tabbtn-memory" class="tabbtn" onclick="setTab('memory')">Memory</button>
    <button id="tabbtn-models" class="tabbtn" onclick="setTab('models')">Models</button>
    <button id="tabbtn-incidents" class="tabbtn" onclick="setTab('incidents')">Incidents</button>
    <button id="tabbtn-comms" class="tabbtn" onclick="setTab('comms')">Comms</button>
  </div>

  <div id="tab-overview" class="tab">
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Generated</div>
      <div id=\"meta\" class=\"v\" style=\"font-size:14px; font-weight:500\"></div>
      <div class=\"muted\" style=\"margin-top:8px\">Edits are enabled (protected by Tailscale-only bind). If a token is enabled, it will be saved in this browser.</div>
      <div id=\"tokenWrap\" style=\"margin-top:10px; display:none;\">
        <label class=\"k\">Auth token</label>
        <input id=\"token\" type=\"password\" placeholder=\"token\" />
        <div class=\"controls\" style=\"justify-content:flex-end; margin-top:6px;\">
          <button onclick=\"clearToken()\">Clear token</button>
        </div>
      </div>
      <div class=\"controls\" style=\"margin-top:10px\">
        <button class=\"primary\" onclick=\"load()\">Refresh</button>
      </div>
    </div>
    <div class=\"card\" id=\"counts\"></div>
    <div class=\"card\" id=\"hostHealth\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"concurrency\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"llmUsage\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"modelHealthBanner\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"opsContractPanel\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"faosalePanel\" style=\"min-width:320px\"></div>
    <div class=\"card\" id=\"latestRunsPanel\" style=\"min-width:420px\"></div>
    <div class=\"card\" id=\"latestKickPanel\" style=\"min-width:420px\"></div>
  </div>


  <div class="row" style="margin-bottom:10px">
    <div class="card" style="min-width:640px; flex:1" id="workflowsPanel">
      <div class="k">Active workflows (by root task)</div>
      <div class="muted" style="margin-top:4px">Loading...</div>
    </div>
  </div>

  <div class="row" style="margin-bottom:10px">
    <div class="card" style="min-width:360px; flex:1">
      <div class="k">Agent ownership matrix</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:150px; flex:1">
          <label class="k">agent</label>
          <select id="owner_agent">
            <option value="">all</option>
          </select>
        </div>
        <div style="min-width:150px; flex:1">
          <label class="k">task status</label>
          <select id="owner_status">
            <option value="">all</option>
            <!-- populated dynamically from allowedStatuses -->
          </select>
        </div>
      </div>
      <div id="ownershipMeta" class="muted" style="margin-top:8px">No active assignments.</div>
      <pre id="ownershipRows" style="margin-top:8px; max-height:220px; overflow:auto">NO_DATA</pre>
    </div>
  </div>

  </div> <!-- /tab-overview -->

  <div id="tab-workstreams" class="tab">
    <h3>Workstreams</h3>
    <div id="workstreamSummary" class="row" style="margin-bottom:10px"></div>
    <div class="row" style="margin-bottom:12px; align-items:flex-start;">
      <div class="card" style="flex:2; min-width:640px;">
        <div class="k">Workstream progress</div>
        <div id="workstreamProgress" style="margin-top:8px"></div>
      </div>
      <div class="card" style="flex:1; min-width:280px;">
        <div class="k">Attention / triage</div>
        <div id="workstreamAttention" style="margin-top:8px"></div>
      </div>
    </div>
    <div class="card">
      <div class="k">Workstream milestones</div>
      <div id="workstreamMilestones" style="margin-top:8px"></div>
    </div>
  </div>

  <div id="tab-memory" class="tab">
  <h3>Memory</h3>

  <!-- Phase 1: Status cards -->
  <div class="row" style="margin-bottom:10px; align-items:stretch;">
    <div class="card" style="min-width:200px">
      <div class="k">Corpus</div>
      <div id="mem_corpus" style="font-size:14px; font-weight:500">Loading...</div>
    </div>
    <div class="card" style="min-width:200px">
      <div class="k">Source breakdown</div>
      <div id="mem_sources" style="font-size:13px">Loading...</div>
    </div>
    <div class="card" style="min-width:280px">
      <div class="k">Capability health</div>
      <div id="mem_health" style="font-size:13px">Loading...</div>
    </div>
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">File inventory</div>
      <div class="muted">Most recently modified first</div>
      <div class="controls" style="margin:6px 0">
        <button onclick="loadMemoryStatus()">Refresh</button>
        <button class="primary" onclick="reindexMemory()">Reindex</button>
      </div>
      <pre id="mem_files" style="margin-top:6px; max-height:240px; overflow:auto; font-size:12px">Loading...</pre>
      <div id="mem_viewer" style="display:none; margin-top:10px; border-top:1px solid #ddd; padding-top:10px">
        <div style="display:flex; justify-content:space-between; align-items:center">
          <div class="k" id="mem_viewer_title">File viewer</div>
          <button onclick="closeMemViewer()" style="font-size:12px">Close</button>
        </div>
        <pre id="mem_viewer_content" style="margin-top:6px; max-height:400px; overflow:auto; font-size:12px; white-space:pre-wrap; word-break:break-word"></pre>
      </div>
    </div>
  </div>

  <!-- Existing search cards -->
  <div class="row" style="margin-bottom:10px; align-items:stretch;">
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">Memory search</div>
      <div class="muted">Search MEMORY.md + memory/*.md as document snippets</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:220px; flex:2">
          <label class="k">query</label>
          <input id="memory_q" type="text" placeholder="e.g. decision, blocker, kas" />
        </div>
      </div>
      <div id="memory_search_meta" class="memory-meta" style="margin-top:8px"></div>
      <div id="memory_results" style="margin-top:8px; max-height: 320px; overflow:auto"></div>
      <div class="muted">Searches local memory corpus and returns line-aware snippets.</div>
    </div>
    <div class="card" style="min-width:320px; flex:1">
      <div class="k">Global search</div>
      <div class="muted">Search across tasks + C.TASK_LOG tail + 5WHY incidents</div>
      <div class="row" style="margin-top:8px">
        <div style="min-width:220px; flex:2">
          <label class="k">query</label>
          <input id="global_q" type="text" placeholder="e.g. timeout, device_token_mismatch, T147" />
        </div>
      </div>
      <pre id="global_results" style="margin-top:8px; max-height: 320px; overflow:auto">Type to search…</pre>
      <div class="muted">Tip: <b>⌘/Ctrl+Shift+K</b> to focus global search. Requests auto-cancel while typing.</div>
    </div>
  </div>
  </div> <!-- /tab-memory -->

  <div id="tab-automations" class="tab">
    <h3>Automations</h3>
    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron jobs</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">search</label>
            <input id="cron_q" type="text" placeholder="name/id (e.g. worker, progress, ef5d)" />
          </div>
          <div style="min-width:180px; flex:1">
            <label class="k">filter</label>
            <select id="cron_filter">
              <option value="">all</option>
              <option value="errors">errors only</option>
              <option value="enabled">enabled only</option>
              <option value="disabled">disabled only</option>
            </select>
          </div>
        </div>
        <div class="muted" style="margin-top:8px">Sort: errors desc → status (error first) → last-run age desc.</div>
        <div style="overflow:auto; margin-top:10px; max-height: 520px;">
          <table id="cronTable" style="margin-top:0">
            <thead>
              <tr>
                <th>Name</th>
                <th style="width:80px">Enabled</th>
                <th style="width:150px">Cadence</th>
                <th style="width:130px">Last run</th>
                <th style="width:90px">Dur</th>
                <th style="width:90px">Status</th>
                <th style="width:90px">Errs</th>
                <th style="width:130px">Next run</th>
                <th style="width:90px">Timeout</th>
                <th style="width:200px">Model</th>
                <th style="width:120px">Raw</th>
              </tr>
            </thead>
            <tbody id="cronTableBody"></tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="row" style="margin-bottom:10px">
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Concurrency / utilization</div>
        <pre id="concurrency" style="margin-top:8px; max-height: 220px; overflow:auto">NO_DATA</pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Cron runtime telemetry</div>
        <pre id="cronTelemetry" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Model health / fallback observability</div>
        <pre id="modelObservability" style="margin-top:8px; max-height: 160px; overflow:auto"></pre>
        <div style="overflow:auto; margin-top:8px; max-height: 160px;">
          <table style="margin-top:0">
            <thead>
              <tr>
                <th>Job</th>
                <th style="width:70px">Status</th>
                <th style="width:50px">CE</th>
                <th style="width:70px">Age</th>
                <th>Error excerpt</th>
              </tr>
            </thead>
            <tbody id="modelObservabilityTableBody"></tbody>
          </table>
        </div>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">5WHY incident timeline (headings)</div>
        <pre id="incidents" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
      </div>
      <div class="card" style="min-width:320px; flex:1">
        <div class="k">Sessions (recent)</div>
        <div class="row" style="margin-top:8px">
          <div style="min-width:180px; flex:1">
            <label class="k">agent</label>
            <select id="sess_agent">
              <option value="">all</option>
            </select>
          </div>
        </div>
        <pre id="sessions" style="margin-top:8px; max-height: 220px; overflow:auto"></pre>
        <div class="row" style="margin-top:8px">
          <div style="min-width:220px; flex:2">
            <label class="k">sessionKey</label>
            <input id="sess_key" type="text" placeholder="agent:main:..." />
          </div>
          <div style="min-width:140px; flex:1">
            <label class="k">tag</label>
            <input id="sess_tag" type="text" placeholder="Kas DM" />
          </div>
        </div>
        <div class="controls" style="justify-content:flex-end; margin-top:8px">
          <button onclick="clearSessionTag()">Clear tag</button>
          <button class="primary" onclick="saveSessionTag()">Save tag</button>
        </div>
        <div class="muted" style="margin-top:8px">Best-effort: reads local agent session index; no message contents.</div>
      </div>
    </div>
  </div> <!-- /tab-automations -->

  <div id="tab-tasks" class="tab">
  <h3>Tasks</h3>
  <div id="taskCounts" class="row" style="margin-bottom:8px"></div>
  <div class="row" style="margin-bottom:10px; align-items:center; gap:8px; flex-wrap:wrap;">
    <div style="max-width:280px; width:100%;">
      <input id="task_q" type="text" placeholder="Search tasks..." oninput="applyTaskFilters()" />
    </div>
    <select id="task_status" onchange="applyTaskFilters()" style="min-width:130px;">
      <option value="">All statuses</option>
    </select>
    <select id="task_prio" onchange="applyTaskFilters()" style="min-width:110px;">
      <option value="">All priorities</option>
      <option value="critical">critical</option>
      <option value="high">high</option>
      <option value="medium">medium</option>
      <option value="low">low</option>
      <option value="backlog">backlog</option>
    </select>
    <button onclick="clearTaskFilters()">Clear</button>
    <div class="muted">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus search.</div>
  </div>
  <div class="row" style="align-items:flex-start; gap:12px;">
    <div style="flex:2; min-width:620px;">
      <table>
        <thead>
          <tr><th style=\"width:70px\">ID</th><th>Title</th><th style=\"width:130px\">Status</th><th style=\"width:90px\">Priority</th><th style=\"width:520px\">Actions</th></tr>
        </thead>
        <tbody id=\"tasks\"></tbody>
      </table>
    </div>
    <div id="taskDetailPane" class="card" style="flex:1; min-width:340px; position:sticky; top:12px; max-height:70vh; overflow:auto;">
      <div class="k">Task details</div>
      <div class="muted" style="margin-top:8px">Select a task row to inspect full payload + metadata.</div>
    </div>
  </div>
  </div> <!-- /tab-tasks -->

  <div id="tab-activity" class="tab">
  <h3>Activity feed</h3>
  <div class=\"row\" style=\"margin-bottom:10px\">
    <div class=\"card\" style=\"min-width:320px\">
      <div class=\"k\">Filters (persisted in URL)</div>
      <div class=\"row\" style=\"margin-top:8px\">
        <div style=\"min-width:140px; flex:1\">
          <label class=\"k\">kind</label>
          <select id=\"f_kind\">
            <option value=\"\">all</option>
            <option value=\"status\">status</option>
            <option value=\"note\">note</option>
            <option value=\"tasklog\">tasklog</option>
            <option value=\"cron\">cron</option>
            <option value=\"session\">session</option>
          </select>
        </div>
        <div style=\"min-width:160px; flex:2\">
          <label class=\"k\">task</label>
          <input id=\"f_task\" type=\"text\" placeholder=\"e.g. T133\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">since (UTC)</label>
          <input id=\"f_since\" type=\"date\" />
        </div>
        <div style=\"min-width:160px; flex:1\">
          <label class=\"k\">until (UTC)</label>
          <input id=\"f_until\" type=\"date\" />
        </div>
      </div>
      <div class=\"controls\" style=\"justify-content:flex-end; margin-top:10px\">
        <button onclick=\"clearActivityFilters()\">Clear</button>
        <button class=\"primary\" onclick=\"applyActivityFilters()\">Apply</button>
      </div>
      <div class=\"muted\" style=\"margin-top:8px\">Tip: press <b>⌘K</b> / <b>Ctrl+K</b> to focus the task filter.</div>
    </div>
    <div class=\"card\" style=\"flex: 1; min-width:320px\">
      <div class=\"k\">Latest events</div>
      <pre id=\"activity\" style=\"margin-top:8px; max-height: 320px; overflow:auto\"></pre>
    </div>
  </div>

  <h3>Recent C.TASK_LOG tail</h3>
  <pre id=\"log\"></pre>
  </div> <!-- /tab-activity -->

  <div id="tab-models" class="tab">
    <div id="models-content"></div>
  </div> <!-- /tab-models -->

  <div id="tab-incidents" class="tab">
    <h3>Incidents</h3>
    <div class="row" style="margin-bottom:10px; align-items:stretch;">
      <div class="card" id="incidentStats" style="min-width:200px">
        <div class="k">Last 24h</div>
        <div id="incStatsContent" style="font-size:14px">Loading...</div>
      </div>
      <div class="card" style="min-width:400px; flex:1">
        <div class="k">Filters</div>
        <div class="controls" style="margin-top:6px; flex-wrap:wrap;">
          <select id="inc_severity" style="max-width:120px">
            <option value="">All severities</option>
            <option value="critical">critical</option>
            <option value="error">error</option>
            <option value="warning">warning</option>
            <option value="info">info</option>
          </select>
          <select id="inc_category" style="max-width:180px">
            <option value="">All categories</option>
          </select>
          <select id="inc_resolved" style="max-width:120px">
            <option value="">All</option>
            <option value="false" selected>Open</option>
            <option value="true">Resolved</option>
          </select>
          <button class="primary" onclick="loadIncidents()">Filter</button>
        </div>
      </div>
    </div>
    <div style="overflow:auto">
      <table>
        <thead>
          <tr>
            <th style="width:160px">Time</th>
            <th style="width:70px">Severity</th>
            <th style="width:140px">Category</th>
            <th style="width:100px">Source</th>
            <th>Summary</th>
            <th style="width:60px">Detail</th>
          </tr>
        </thead>
        <tbody id="incidentTableBody"></tbody>
      </table>
    </div>
  </div> <!-- /tab-incidents -->

  <div id="tab-comms" class="tab">
    <h3>Communications</h3>
    <div id="comms-content">Loading...</div>
  </div> <!-- /tab-comms -->

  <div id=\"toast\" class=\"toast\"></div>

<script src="/app.js?v=20260304b"></script>
</body>
</html>"""


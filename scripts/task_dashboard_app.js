function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.style.display = 'block';
  setTimeout(() => { t.style.display = 'none'; }, 2800);
}

const TOKEN_KEY = 'taskdash.token';
const TASK_DETAIL_KEY = 'taskdash.taskDetailId';

// Canonical status list — populated from server on first load, fallback if not yet loaded.
let ALLOWED_STATUSES = ['pending', 'in-progress', 'blocked', 'review', 'done'];

function getToken() {
  try { return localStorage.getItem(TOKEN_KEY) || ''; } catch(e) { return ''; }
}
function setToken(v) {
  try { localStorage.setItem(TOKEN_KEY, v || ''); } catch(e) {}
}
function clearToken() {
  setToken('');
  const el = document.getElementById('token');
  if (el) el.value = '';
  toast('Token cleared');
}

async function post(path, body) {
  const tokenEl = document.getElementById('token');
  const token = ((tokenEl ? tokenEl.value : '') || getToken() || '').trim();
  if (token) setToken(token);

  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['X-Auth-Token'] = token;

  const res = await fetch(path, {
    method: 'POST',
    headers,
    body: JSON.stringify(body)
  });
  const txt = await res.text();
  let data = {};
  try { data = JSON.parse(txt); } catch (e) { data = {raw: txt}; }
  if (!res.ok) {
    throw new Error(data.error || txt || `HTTP ${res.status}`);
  }
  return data;
}

async function setStatus(id) {
  const sel = document.getElementById(`status-${id}`);
  const status = sel.value;
  try {
    await post(`/api/task/${id}/status`, {status});
    toast(`T${id} status -> ${status}`);
    await load();
  } catch (e) {
    toast(`Error: ${e.message}`);
  }
}

async function addNote(id) {
  const ta = document.getElementById(`note-${id}`);
  const note = ta.value.trim();
  if (!note) { toast('Note empty'); return; }
  try {
    await post(`/api/task/${id}/note`, {note});
    ta.value = '';
    toast(`Note added to T${id}`);
    await load();
  } catch (e) {
    toast(`Error: ${e.message}`);
  }
}


function taskById(taskId) {
  const id = Number(taskId);
  const tasks = Array.isArray(lastState && lastState.tasks) ? lastState.tasks : [];
  return tasks.find(t => Number(t && t.id) === id) || null;
}

function buildAiContext(task) {
  if (!task || typeof task !== 'object') return '';
  const deps = taskDeps(task);
  const parts = [
    `Task: T${task.id} — ${task.title || ''}`,
    `Status: ${task.status || 'pending'} | Priority: ${task.priority || 'n/a'}`,
    deps.length ? `Dependencies: ${deps.join(', ')}` : 'Dependencies: none',
    task.description ? `Description: ${task.description}` : '',
    task.details ? `Details: ${task.details}` : '',
    task.blocker ? `Current blocker: ${task.blocker}` : '',
    task.stuckReason ? `Stuck reason: ${task.stuckReason}` : '',
    task.testStrategy ? `Acceptance/Test: ${task.testStrategy}` : '',
  ].filter(Boolean);
  return parts.join('\n');
}

async function copyAiContext(taskId) {
  const task = taskById(taskId);
  if (!task) { toast(`Task T${taskId} not found`); return; }
  const payload = buildAiContext(task);
  try {
    await navigator.clipboard.writeText(payload);
    toast(`AI context copied for T${taskId}`);
  } catch (e) {
    toast(`Clipboard error: ${e.message}`);
  }
}

function inferRelatedFiles(task) {
  const raw = [task && task.title, task && task.description, task && task.details]
    .filter(Boolean)
    .join('\n');
  if (!raw) return [];
  const out = [];
  const add = (v) => {
    const s = String(v || '').trim();
    if (!s) return;
    if (!out.includes(s)) out.push(s);
  };
  const pathRegex = /(?:docs|scripts|memory|roles|tests|data)\/[\w./-]+/g;
  for (const m of raw.match(pathRegex) || []) add(m.replace(/[).,;:]$/, ''));
  const fileRegex = /\b[\w.-]+\.(?:md|py|js|json|ts|sh|yml|yaml|toml|sol)\b/g;
  for (const m of raw.match(fileRegex) || []) add(m.replace(/[).,;:]$/, ''));
  return out.slice(0, 6);
}

function openRelatedFiles(taskId) {
  const task = taskById(taskId);
  if (!task) { toast(`Task T${taskId} not found`); return; }
  const files = inferRelatedFiles(task);
  if (!files.length) {
    const gq = document.getElementById('global_q');
    if (gq) {
      gq.value = `T${taskId} ${task.title || ''}`;
      runGlobalSearch(gq.value);
    }
    toast(`No explicit file paths; ran global search for T${taskId}`);
    return;
  }
  for (const f of files) {
    window.open(`/api/search?q=${encodeURIComponent(f)}`, '_blank');
  }
  toast(`Opened ${files.length} related file searches for T${taskId}`);
}

function fillBlockTemplate(taskId) {
  const ta = document.getElementById(`note-${taskId}`);
  if (!ta) return;
  const msg = [
    `BLOCKER: <dependency_missing>`,
    `Needed from external owner: <exact dependency>`,
    `Attempted: <what was tried this run>`,
    `Impact: <what cannot proceed>`,
    `Next when unblocked: <next concrete step>`
  ].join('\n');
  ta.value = msg;
  ta.focus();
  toast(`Block template inserted for T${taskId}`);
}

function fillSplitTemplate(taskId) {
  const ta = document.getElementById(`note-${taskId}`);
  if (!ta) return;
  const msg = [
    `SPLIT PLAN:`,
    `- Child A: <small deliverable>`,
    `- Child B: <small deliverable>`,
    `- Child C: <small deliverable>`,
    `Reason split needed: <why current scope is too large/timeboxed>`,
    `Immediate next task to run: <child id or description>`
  ].join('\n');
  ta.value = msg;
  ta.focus();
  toast(`Split template inserted for T${taskId}`);
}

function pickSessionTagFields(sessionKey, tag) {
  const k = document.getElementById('sess_key');
  const t = document.getElementById('sess_tag');
  if (k) k.value = sessionKey || '';
  if (t) t.value = tag || '';
}

async function saveSessionTag() {
  const k = document.getElementById('sess_key');
  const t = document.getElementById('sess_tag');
  const sessionKey = ((k ? k.value : '') || '').trim();
  const tag = ((t ? t.value : '') || '').trim();
  if (!sessionKey) { toast('sessionKey required'); return; }
  try {
    await post('/api/session/tag', { sessionKey, tag });
    toast(tag ? `Tag saved for session` : `Tag cleared`);
    await load();
  } catch (e) {
    toast(`Error: ${e.message}`);
  }
}

async function clearSessionTag() {
  const k = document.getElementById('sess_key');
  const sessionKey = ((k ? k.value : '') || '').trim();
  if (!sessionKey) { toast('sessionKey required'); return; }
  try {
    await post('/api/session/tag', { sessionKey, tag: '' });
    const t = document.getElementById('sess_tag');
    if (t) t.value = '';
    toast('Tag cleared');
    await load();
  } catch (e) {
    toast(`Error: ${e.message}`);
  }
}

function badgeClass(status) {
  if (status === 'done') return 'badge done';
  if (status === 'review') return 'badge review';
  if (status === 'blocked') return 'badge blocked';
  if (status === 'stuck') return 'badge stuck';
  if (status === 'in-progress') return 'badge inprogress';
  if (status === 'changes-requested') return 'badge changes-requested';
  if (status === 'backlog') return 'badge backlog';
  return 'badge pending';
}

function getSelectedTaskId() {
  const u = new URL(window.location.href);
  const fromUrl = Number(u.searchParams.get('taskId'));
  if (Number.isFinite(fromUrl) && fromUrl > 0) return fromUrl;
  try {
    const fromStore = Number(localStorage.getItem(TASK_DETAIL_KEY));
    if (Number.isFinite(fromStore) && fromStore > 0) return fromStore;
  } catch (e) {}
  return null;
}

function setSelectedTaskId(taskId) {
  const id = Number(taskId);
  if (!Number.isFinite(id) || id <= 0) return;
  const u = new URL(window.location.href);
  u.searchParams.set('taskId', String(id));
  window.history.replaceState({}, '', u.toString());
  try { localStorage.setItem(TASK_DETAIL_KEY, String(id)); } catch (e) {}
}

function taskDeps(task) {
  if (!task || typeof task !== 'object') return [];
  const raw = Array.isArray(task.dependsOn) ? task.dependsOn : (Array.isArray(task.dependencies) ? task.dependencies : []);
  return raw.map(x => Number(x)).filter(x => Number.isFinite(x));
}

function renderTaskChip(task, extra) {
  if (!task || typeof task !== 'object') return '';
  const st = (task.status || 'pending').toString();
  const title = (task.title || '').toString();
  const snippet = title.length > 72 ? `${title.slice(0, 72)}…` : title;
  const ext = extra ? ` · ${extra}` : '';
  return `<span class="${badgeClass(st)}" style="cursor:pointer; margin:2px;" title="${title}${ext}" onclick="setSelectedTaskId(${Number(task.id)}); load();">T${Number(task.id)} ${st}${ext}</span>`;
}

function blockerPathForTask(task, byId) {
  const out = [];
  if (!task || typeof task !== 'object') return out;
  const visited = new Set();
  const q = taskDeps(task).map(id => ({ id, depth: 0 }));
  while (q.length) {
    const cur = q.shift();
    if (!cur || visited.has(cur.id)) continue;
    visited.add(cur.id);
    const dep = byId.get(cur.id);
    if (!dep) continue;
    const st = (dep.status || '').toString();
    const blocker = (dep.blocker || dep.stuckReason || '').toString();
    if (st === 'blocked' || st === 'stuck') {
      out.push({ id: cur.id, status: st, blocker: blocker || 'none', depth: cur.depth });
      continue;
    }
    for (const n of taskDeps(dep)) q.push({ id: n, depth: cur.depth + 1 });
  }
  return out;
}

function escapeHtml(s) {
  return String(s == null ? '' : s)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function renderLatestRunsPanel(runs) {
  const el = document.getElementById('latestRunsPanel');
  if (!el) return;

  const arr = Array.isArray(runs) ? runs : [];
  if (!arr.length) {
    el.innerHTML = `<div class="k">Latest runs</div><pre style="margin-top:10px; max-height:220px; overflow:auto">NO_DATA</pre>`;
    return;
  }

  const lines = [];
  for (const r of arr.slice(0, 24)) {
    const taskId = Number(r && r.taskId);
    const task = Number.isFinite(taskId) && taskId >= 0 ? `T${taskId}` : 'n/a';
    const execIdRaw = String((r && r.execId) || 'n/a');
    const execId = execIdRaw.length > 72 ? `${execIdRaw.slice(0, 72)}…` : execIdRaw;
    const runIdRaw = String((r && r.runId) || 'n/a');
    const runId = runIdRaw.length > 42 ? `${runIdRaw.slice(0, 42)}…` : runIdRaw;
    const started = String((r && r.startedAtIso) || 'unknown');
    const ended = String((r && r.endedAtIso) || 'unknown');
    const dur = String((r && r.durationText) || 'n/a');
    const outcome = String((r && r.outcome) || 'unknown');
    const reason = String((r && (r.blocker || r.reason)) || '').trim();
    const result = reason ? `${outcome} (${reason})` : outcome;
    lines.push(`${task} | execId=${execId} | runId=${runId} | start=${started} | end=${ended} | dur=${dur} | outcome=${result}`);
  }

  el.innerHTML = `
    <div class="k">Latest runs</div>
    <pre style="margin-top:10px; max-height:220px; overflow:auto">${escapeHtml(lines.join('\n'))}</pre>
    <div class="muted">Source: run_task_map worker_envelope events (execId is primary key).</div>
  `;
}

function renderLatestKickPanel(kicks) {
  const el = document.getElementById('latestKickPanel');
  if (!el) return;

  const arr = Array.isArray(kicks) ? kicks : [];
  if (!arr.length) {
    el.innerHTML = `<div class="k">Latest kick attempts</div><pre style="margin-top:10px; max-height:220px; overflow:auto">NO_DATA</pre>`;
    return;
  }

  const lines = [];
  for (const row of arr.slice(0, 24)) {
    const ts = String((row && row.tsIso) || 'unknown');
    const outcome = String((row && row.outcome) || 'error');
    const reason = String((row && row.reason) || '').trim();
    const result = reason ? `${outcome} (${reason})` : outcome;
    const idx = Number(row && row.kickIndex);
    const total = Number(row && row.kicksPlanned);
    const idxTxt = Number.isFinite(idx) && Number.isFinite(total) && total > 0 ? ` | idx=${idx}/${total}` : '';
    const dur = String((row && row.durationText) || 'n/a');
    const active = Number(row && row.activeLanes);
    const target = Number(row && row.targetLanes);
    const missing = Number(row && row.missingLanes);
    const fresh = Number(row && row.freshHeartbeatLanes);
    const force = Boolean(row && row.forceKick);
    const activePaths = Array.isArray(row && row.activeLanePaths) ? row.activeLanePaths : [];
    const activeTxt = activePaths.length ? ` | active=${activePaths.slice(0, 4).join(',')}${activePaths.length > 4 ? ',...' : ''}` : '';
    lines.push(`${ts} | outcome=${result}${idxTxt} | dur=${dur} | lanes=${active}/${target} missing=${missing} freshHb=${fresh} force=${force}${activeTxt}`);
  }

  el.innerHTML = `
    <div class="k">Latest kick attempts</div>
    <pre style="margin-top:10px; max-height:220px; overflow:auto">${escapeHtml(lines.join('\n'))}</pre>
    <div class="muted">Source: worker_kick outcomes telemetry (ran|already-running|not-due|timeout|error).</div>
  `;
}

function renderWorkflowsPanel(payload) {
  const el = document.getElementById('workflowsPanel');
  if (!el) return;

  const d = (payload && typeof payload === 'object') ? payload : {};
  const workflows = Array.isArray(d.workflows) ? d.workflows : [];

  if (!workflows.length) {
    el.innerHTML = '<div class="k">Active workflows (by root task)</div><div class="muted" style="margin-top:6px">No workflows found.</div>';
    return;
  }

  // Status color map
  const statusColors = {
    'done': '#10b981', 'review': '#eab308', 'in-progress': '#3b82f6',
    'blocked': '#ef4444', 'pending': '#9ca3af', 'stuck': '#f97316',
    'changes-requested': '#ec4899', 'backlog': '#d4d4d4',
  };

  const rows = [];
  for (const wf of workflows) {
    const rootId = Number(wf.rootId);
    const title = escapeHtml(String(wf.title || '').slice(0, 80));
    const status = String(wf.status || 'pending');
    const desc = Number(wf.descendants || 0);
    const done = Number(wf.done || 0);
    const prog = desc ? Math.round(done * 100 / desc) : 0;
    const priority = escapeHtml(String(wf.priority || ''));
    const assignee = escapeHtml(String(wf.assignee || ''));

    // Mini progress bar
    const sc = wf.statusCounts || {};
    const segmentOrder = [
      { key: 'done', color: '#10b981' },
      { key: 'review', color: '#eab308' },
      { key: 'in-progress', color: '#3b82f6' },
      { key: 'blocked', color: '#ef4444' },
      { key: 'stuck', color: '#f97316' },
      { key: 'pending', color: '#9ca3af' },
    ];
    const barSegs = desc ? segmentOrder
      .filter(s => (sc[s.key] || 0) > 0)
      .map(s => `<div style="height:100%;width:${((sc[s.key]||0)/desc*100).toFixed(1)}%;background:${s.color}"></div>`)
      .join('') : '';

    const badgeCls = status === 'done' ? 'done' : (status === 'blocked' ? 'blocked' : (status === 'review' ? 'review' : (status === 'in-progress' ? 'inprogress' : 'pending')));
    const backUrl = encodeURIComponent(window.location.pathname + window.location.search);

    rows.push(
      `<tr>`
      + `<td style="font-weight:600"><a href="/tasks/${rootId}?tab=children&from=/" style="color:#2563eb;text-decoration:none">T${rootId}</a></td>`
      + `<td><a href="/tasks/${rootId}?from=/" style="color:inherit;text-decoration:none">${title}</a></td>`
      + `<td><span class="badge ${badgeCls}" style="font-size:10px">${escapeHtml(status)}</span></td>`
      + `<td style="font-size:12px">${priority}</td>`
      + `<td style="font-size:12px">${assignee || '<span class="muted">—</span>'}</td>`
      + `<td style="text-align:right;font-size:12px">${done}/${desc}</td>`
      + `<td style="width:100px">`
      + `<div style="display:flex;height:8px;border-radius:4px;overflow:hidden;background:#e5e7eb">${barSegs}</div>`
      + `<div class="muted" style="text-align:right;font-size:10px">${prog}%</div>`
      + `</td>`
      + `</tr>`
    );
  }

  el.innerHTML = '<div class="k">Active workflows (by root task)</div>'
    + '<table style="margin-top:8px;font-size:13px"><thead><tr>'
    + '<th style="width:60px">Root</th><th>Title</th><th style="width:90px">Status</th>'
    + '<th style="width:70px">Priority</th><th style="width:80px">Assignee</th>'
    + '<th style="width:60px;text-align:right">Done</th><th style="width:100px">Progress</th>'
    + '</tr></thead><tbody>' + rows.join('') + '</tbody></table>';
}

function renderWorkstreamsPanel(payload) {
  const summaryEl = document.getElementById('workstreamSummary');
  const progressEl = document.getElementById('workstreamProgress');
  const attentionEl = document.getElementById('workstreamAttention');
  const milestoneEl = document.getElementById('workstreamMilestones');

  const d = (payload && typeof payload === 'object') ? payload : {};
  const buckets = d.statusBuckets || {};
  const streams = Array.isArray(d.streams) ? d.streams : [];

  if (summaryEl) {
    const total = Number(buckets.total || 0);
    const done = Number(buckets.done || 0);
    const blocked = Number(buckets.blocked || 0);
    const review = Number(buckets.review || 0);
    const active = Number(buckets.active || 0);
    const cards = [
      ['Total', total],
      ['Done', done],
      ['Active', active],
      ['Blocked', blocked],
      ['Review', review],
    ];
    summaryEl.innerHTML = cards
      .map(([label, value]) => `<div class="card" style="min-width:120px; flex:1"><div class="k">${escapeHtml(label)}</div><div class="v">${value}</div></div>`)
      .join('');
  }

  if (!progressEl || !attentionEl || !milestoneEl) return;

  if (!streams.length) {
    const noData = '<div class="muted">No workstream data available.</div>';
    progressEl.innerHTML = noData;
    attentionEl.innerHTML = noData;
    milestoneEl.innerHTML = noData;
    return;
  }

  const progressHtml = [];
  for (const ws of streams) {
    const total = Number(ws.total || 0);
    const done = Number(ws.done || 0);
    const active = Number(ws.active || 0);
    const blocked = Number(ws.blocked || 0);
    const review = Number(ws.review || 0);
    const prog = total ? Math.max(0, Math.min(100, Number(ws.progress || 0))) : 0;
    const next = ws.nextUp || null;

    const nextTxt = next && Number.isFinite(Number(next.id))
      ? `<a href="/tasks/${Number(next.id)}?from=${encodeURIComponent(window.location.pathname + window.location.search)}">T${Number(next.id)} · ${escapeHtml(String(next.title || `Task ${next.id}`))}</a> (${escapeHtml(String(next.status || 'pending'))})`
      : '<span class="muted">None</span>';

    const ms = Array.isArray(ws.milestones) ? ws.milestones : [];
    const msTxt = ms.length ? `${ms.join(', ')}%` : 'none';

    // Segmented progress bar: each status gets its own color slice.
    const sc = ws.statusCounts || {};
    const segmentOrder = [
      { key: 'done',              color: '#10b981', label: 'Done' },
      { key: 'review',            color: '#eab308', label: 'Review' },
      { key: 'in-progress',       color: '#3b82f6', label: 'In progress' },
      { key: 'changes-requested', color: '#ec4899', label: 'Changes req.' },
      { key: 'stuck',             color: '#f97316', label: 'Stuck' },
      { key: 'blocked',           color: '#ef4444', label: 'Blocked' },
      { key: 'pending',           color: '#9ca3af', label: 'Pending' },
      { key: 'backlog',           color: '#d4d4d4', label: 'Backlog' },
    ];
    const barSegments = total ? segmentOrder
      .filter(s => (sc[s.key] || 0) > 0)
      .map(s => {
        const pct = ((sc[s.key] || 0) / total * 100).toFixed(1);
        return `<div style="height:100%;width:${pct}%;background:${s.color}" title="${s.label}: ${sc[s.key]}"></div>`;
      }).join('') : '';

    // Status summary line with colored counts
    const statusParts = segmentOrder
      .filter(s => (sc[s.key] || 0) > 0)
      .map(s => `<span style="color:${s.color};font-weight:600">${sc[s.key]}</span> ${s.label.toLowerCase()}`);
    const statusLine = statusParts.join(' · ');

    progressHtml.push(`
      <div class="card" style="margin-bottom:8px">`
      + `<div style="display:flex; justify-content:space-between; gap:8px; align-items:center;">`
      + `<div><b>${escapeHtml(String(ws.label || ws.key || 'workstream'))}</b></div>`
      + `<span class="badge ${blocked > 0 ? 'blocked' : (review > 0 ? 'review' : 'done')}">${escapeHtml(String(ws.key || ws.label || ''))}</span>`
      + `</div>`
      + `<div style="margin:8px 0; font-size:12px;">${statusLine}</div>`
      + `<div style="display:flex; height:10px; border-radius:8px; overflow:hidden; background:#e5e7eb;">`
      + barSegments
      + `</div>`
      + `<div class="muted" style="margin-top:6px;">Progress ${prog.toFixed(1)}% · Active: ${active} · Next-up: ${nextTxt} · Milestones: ${escapeHtml(msTxt)}</div>`
      + `</div>`);
  }
  progressEl.innerHTML = progressHtml.join('');

  const attention = d.attention || {};
  const reviewItems = Array.isArray(attention.reviewTasks) ? attention.reviewTasks : [];
  const blockedItems = Array.isArray(attention.blockedWithBlocker) ? attention.blockedWithBlocker : [];

  const att = [];
  att.push('<div style="margin-bottom:6px;"><b>Completed reviews</b></div>');
  if (reviewItems.length) {
    att.push('<ul style="margin:0 0 8px 18px;">');
    for (const it of reviewItems.slice(0, 8)) {
      att.push(`<li><a href="/tasks/${Number(it.id)}?from=${encodeURIComponent(window.location.pathname + window.location.search)}">T${Number(it.id)}</a> · ${escapeHtml(String(it.title || ''))}</li>`);
    }
    att.push('</ul>');
  } else {
    att.push('<div class="muted">No completed reviews waiting.</div>');
  }

  att.push('<div style="margin-top:8px; margin-bottom:6px;"><b>Blocked with blockers</b></div>');
  if (blockedItems.length) {
    att.push('<ul style="margin:0 0 8px 18px;">');
    for (const it of blockedItems.slice(0, 8)) {
      const ws = escapeHtml(String(it.workstream || ''));
      const blocker = escapeHtml(String(it.blocker || 'blocker pending'));
      att.push(`<li><a href="/tasks/${Number(it.id)}?from=${encodeURIComponent(window.location.pathname + window.location.search)}">T${Number(it.id)}</a> · ${ws}: ${blocker}</li>`);
    }
    att.push('</ul>');
  } else {
    att.push('<div class="muted">No blocked tasks with explicit blocker notes.</div>');
  }
  attentionEl.innerHTML = att.join('');

  const milestones = Array.isArray(attention.milestones) ? attention.milestones : [];
  if (!milestones.length) {
    milestoneEl.innerHTML = '<div class="muted">No milestones reached.</div>';
    return;
  }
  const uniq = new Map();
  for (const m of milestones) {
    const ws = String(m.workstream || m.key || '').toString();
    const label = String(m.label || ws || 'workstream');
    const t = Number(m.threshold || 0);
    if (!label || !Number.isFinite(t)) continue;
    const prev = uniq.get(ws) || [];
    prev.push(t);
    uniq.set(ws, prev);
  }
  const msLines = [];
  for (const [ws, arr] of uniq.entries()) {
    const vals = Array.from(new Set(arr)).sort((a, b) => b - a);
    if (!vals.length) continue;
    msLines.push(`<div>• <b>${escapeHtml(ws)}</b>: ${vals.join(', ')}% completed</div>`);
  }
  milestoneEl.innerHTML = msLines.length ? msLines.join('') : '<div class="muted">No milestones reached.</div>';
}

function taskEvidenceTimeline(taskId) {
  const out = [];
  const id = Number(taskId);
  if (!Number.isFinite(id)) return out;


  const activity = Array.isArray(lastState && lastState.activityTail) ? lastState.activityTail : [];
  for (const e of activity) {
    if (!e || typeof e !== 'object') continue;
    const rawTask = String(e.task || '').toUpperCase();
    if (rawTask !== `T${id}`) continue;
    out.push({
      ts: String(e.ts || ''),
      kind: String(e.kind || ''),
      action: String(e.action || ''),
      status: String(e.status || e.to || ''),
      evidence: String(e.evidence || e.note || ''),
      blocker: String(e.blocker || ''),
    });
  }

  const rawLog = String((lastState && lastState.taskLogTail) || '');
  for (const line of rawLog.split(/\r?\n/)) {
    if (!line.includes(`| T${id} |`)) continue;
    const parts = line.split('|').map(x => x.trim());
    out.push({
      ts: parts[0] || '',
      kind: 'tasklog',
      action: parts[2] || '',
      status: (parts.find(p => p.startsWith('status=')) || '').replace(/^status=/, ''),
      evidence: (parts.find(p => p && !p.includes('status=') && !p.includes('blocker=') && !p.includes('next=')) || line),
      blocker: (parts.find(p => p.startsWith('blocker=')) || '').replace(/^blocker=/, ''),
    });
  }

  out.sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  const dedup = [];
  const seen = new Set();
  for (const x of out) {
    const key = `${x.ts}|${x.kind}|${x.action}|${x.status}|${x.evidence}|${x.blocker}`;
    if (seen.has(key)) continue;
    seen.add(key);
    dedup.push(x);
  }
  return dedup.slice(-40);
}

function taskFieldChangeHistory(task) {
  const id = Number(task && task.id);
  if (!Number.isFinite(id)) return [];

  const history = [];
  const push = (ts, field, from, to, source, note) => {
    const a = (from == null ? '' : String(from)).trim();
    const b = (to == null ? '' : String(to)).trim();
    if (a === b) return;
    history.push({ ts: String(ts || ''), field, from: a, to: b, source: String(source || ''), note: String(note || '') });
  };

  const rawLog = String((lastState && lastState.taskLogTail) || '');
  let prevStatus = null;
  let prevBlocker = null;

  for (const line of rawLog.split(/\r?\n/)) {
    if (!line.includes(`| T${id} |`)) continue;
    const parts = line.split('|').map(x => x.trim());
    const ts = parts[0] || '';
    const action = (parts[2] || '').toLowerCase();
    const evidence = parts[3] || '';
    const statusPart = (parts.find(p => p.startsWith('status=')) || '').replace(/^status=/, '').trim();
    const blockerPart = (parts.find(p => p.startsWith('blocker=')) || '').replace(/^blocker=/, '').trim();

    const mStatus = evidence.match(/\bfrom:\s*([^|]+?)\s*\|\s*to:\s*([^|]+?)\b/i);
    if (action.includes('status change') && mStatus) {
      push(ts, 'status', mStatus[1], mStatus[2], 'task_log', evidence);
    } else if (statusPart) {
      push(ts, 'status', prevStatus, statusPart, 'task_log', action || evidence);
      prevStatus = statusPart;
    }

    if (blockerPart) {
      push(ts, 'blocker', prevBlocker, blockerPart, 'task_log', action || evidence);
      prevBlocker = blockerPart;
    }

    const mPriority = evidence.match(/\bpriority\s*change\s*\|\s*from:\s*([^|]+?)\s*\|\s*to:\s*([^|]+?)\b/i);
    if (mPriority) push(ts, 'priority', mPriority[1], mPriority[2], 'task_log', evidence);

    const mTitle = evidence.match(/\btitle\s*change\s*\|\s*from:\s*([^|]+?)\s*\|\s*to:\s*([^|]+?)\b/i);
    if (mTitle) push(ts, 'title', mTitle[1], mTitle[2], 'task_log', evidence);
  }

  const activity = Array.isArray(lastState && lastState.activityTail) ? lastState.activityTail : [];
  for (const e of activity) {
    if (!e || typeof e !== 'object') continue;
    const rawTask = String(e.task || '').toUpperCase();
    if (rawTask !== `T${id}`) continue;
    if ((e.kind || '') === 'status') {
      push(e.ts, 'status', e.from, e.to, 'activity', 'dashboard event');
    }
  }

  history.sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  const dedup = [];
  const seen = new Set();
  for (const h of history) {
    const key = `${h.ts}|${h.field}|${h.from}|${h.to}|${h.source}`;
    if (seen.has(key)) continue;
    seen.add(key);
    dedup.push(h);
  }
  return dedup.slice(-30);
}

function buildAcceptanceChecklist(task) {
  if (!task || typeof task !== 'object') return [];
  const raw = [];
  const pushLines = (v) => {
    if (v == null) return;
    if (Array.isArray(v)) {
      for (const x of v) pushLines(x);
      return;
    }
    const s = String(v || '').trim();
    if (!s) return;
    for (const part of s.split(/\r?\n|;\s*/)) {
      const line = part.replace(/^[-*\d.)\s]+/, '').trim();
      if (line) raw.push(line);
    }
  };

  pushLines(task.testStrategy);
  pushLines(task.acceptance);
  pushLines(task.acceptanceCriteria);
  pushLines(task.doneCriteria);
  pushLines(task.completionCriteria);
  pushLines(task.description);

  const out = [];
  const seen = new Set();
  for (const line of raw) {
    const low = line.toLowerCase();
    if (low.length < 8) continue;
    const keep = low.includes('ensure ') || low.includes('verify ') || low.includes('must ') || low.includes('should ') || low.includes('check') || low.includes('validat') || low.includes('no regress') || low.includes('render');
    if (!keep) continue;
    if (seen.has(low)) continue;
    seen.add(low);
    out.push(line);
  }
  return out.slice(0, 12);
}

function renderTaskDetail(task) {
  const pane = document.getElementById('taskDetailPane');
  if (!pane) return;
  if (!task || typeof task !== 'object') {
    pane.innerHTML = `<div class="k">Task details</div><div class="muted" style="margin-top:8px">Select a task row to inspect full payload + metadata.</div>`;
    return;
  }

  const allTasks = Array.isArray(lastState && lastState.tasks) ? lastState.tasks : [];
  const byId = new Map(allTasks.map(t => [Number(t.id), t]));
  const deps = taskDeps(task).map(id => byId.get(id)).filter(Boolean);
  const dependents = allTasks.filter(t => taskDeps(t).includes(Number(task.id)));
  const blockerPath = blockerPathForTask(task, byId);
  const timeline = taskEvidenceTimeline(task.id);
  const checklist = buildAcceptanceChecklist(task);
  const fieldHistory = taskFieldChangeHistory(task);

  const sessionKey = (() => {
    const aa = Array.isArray(task.agentAssignments) ? task.agentAssignments : [];
    if (aa.length && aa[0] && aa[0].sessionKey) return String(aa[0].sessionKey);
    return '';
  })();

  const fields = [
    ['id', task.id],
    ['title', task.title || ''],
    ['status', task.status || 'pending'],
    ['priority', task.priority || ''],
    ['dependsOn/dependencies', JSON.stringify(taskDeps(task))],
    ['startedAtMs', task.startedAtMs ?? ''],
    ['updatedAtMs', task.updatedAtMs ?? ''],
    ['completedAtMs', task.completedAtMs ?? ''],
    ['stuckReason', task.stuckReason || ''],
    ['blocker', task.blocker || ''],
  ];
  const rows = fields.map(([k, v]) => `<div><span class="k">${k}:</span> ${String(v)}</div>`).join('');
  const payload = JSON.stringify(task, null, 2);

  const depsHtml = deps.length
    ? deps.map(t => renderTaskChip(t, (t.title || '').toString().slice(0, 42))).join('')
    : '<span class="muted">none</span>';
  const dependentsHtml = dependents.length
    ? dependents.slice(0, 24).map(t => renderTaskChip(t, (t.title || '').toString().slice(0, 42))).join('')
    : '<span class="muted">none</span>';
  const blockerPathHtml = blockerPath.length
    ? blockerPath.map(x => {
        const tt = byId.get(x.id);
        return `<div style="margin:4px 0;">↳ T${x.id} <span class="${badgeClass(x.status)}">${x.status}</span> <span class="muted">blocker=${x.blocker}</span> <span class="muted">${(tt && tt.title) ? tt.title : ''}</span></div>`;
      }).join('')
    : '<div class="muted">No blocked/stuck dependency lineage detected.</div>';

  const checklistHtml = checklist.length
    ? `<ul style="margin:6px 0 0 18px; padding:0;">${checklist.map(item => `<li style="margin:4px 0;">☐ ${escapeHtml(item)}</li>`).join('')}</ul>`
    : '<div class="muted">No explicit acceptance checklist fields found (testStrategy/acceptanceCriteria/doneCriteria).</div>';

  const timelineHtml = timeline.length
    ? timeline.map(ev => {
        const bits = [];
        if (ev.action) bits.push(`action=${escapeHtml(ev.action)}`);
        if (ev.status) bits.push(`status=${escapeHtml(ev.status)}`);
        if (ev.blocker && ev.blocker !== 'none') bits.push(`blocker=${escapeHtml(ev.blocker)}`);
        const evd = ev.evidence ? ` | ${escapeHtml(ev.evidence)}` : '';
        return `<div style="margin:4px 0;">${escapeHtml(ev.ts || 'n/a')} | ${escapeHtml(ev.kind || 'event')} ${bits.join(' ')}${evd}</div>`;
      }).join('')
    : '<div class="muted">No recent execution evidence in TASK_LOG/activity tail.</div>';

  const fieldHistoryHtml = fieldHistory.length
    ? fieldHistory.map(ev => `<div style="margin:4px 0;">${escapeHtml(ev.ts || 'n/a')} | <b>${escapeHtml(ev.field)}</b>: <span class="muted">${escapeHtml(ev.from || '∅')}</span> → <span>${escapeHtml(ev.to || '∅')}</span> <span class="muted">(${escapeHtml(ev.source || 'unknown')})</span></div>`).join('')
    : '<div class="muted">No field-change evidence yet (status/priority/blocker/title).</div>';

  const sessionLinkHtml = sessionKey
    ? `<div style="margin-top:8px;"><div class="k">Associated session ID</div><pre style="margin-top:6px; max-height:120px; overflow:auto;">${escapeHtml(sessionKey)}</pre><div class="muted">Session ID shown inline (no redirect link).</div></div>`
    : `<div style="margin-top:8px;" class="muted">No associated session mapped yet.</div>`;

  pane.innerHTML = `
    <div class="k">Task details — T${task.id}</div>
    <div style="margin-top:8px; display:grid; gap:6px;">${rows}</div>
    ${sessionLinkHtml}

    <div style="margin-top:10px;">
      <div class="k">Dependency mini-graph</div>
      <div style="margin-top:6px;"><span class="muted">depends on:</span> ${depsHtml}</div>
      <div style="margin-top:6px;"><span class="muted">dependents:</span> ${dependentsHtml}</div>
    </div>

    <div style="margin-top:10px;">
      <div class="k">Blocker path</div>
      <div style="margin-top:6px;">${blockerPathHtml}</div>
    </div>

    <div style="margin-top:10px;">
      <div class="k">Acceptance checklist</div>
      <div style="margin-top:6px; border:1px solid #e5e7eb; border-radius:8px; padding:8px; background:#fafafa;">${checklistHtml}</div>
    </div>

    <div style="margin-top:10px;">
      <div class="k">Field-change history (audit)</div>
      <div style="margin-top:6px; max-height:22vh; overflow:auto; border:1px solid #e5e7eb; border-radius:8px; padding:8px; background:#fafafa;">${fieldHistoryHtml}</div>
    </div>

    <div style="margin-top:10px;">
      <div class="k">Execution evidence timeline</div>
      <div style="margin-top:6px; max-height:28vh; overflow:auto; border:1px solid #e5e7eb; border-radius:8px; padding:8px; background:#fafafa;">${timelineHtml}</div>
    </div>

    <details style="margin-top:10px;" open>
      <summary><b>Full payload</b></summary>
      <pre style="margin-top:8px; max-height:42vh; overflow:auto;">${payload}</pre>
    </details>
  `;
}

function urlParams() {
  const u = new URL(window.location.href);
  return u.searchParams;
}

let lastState = null;
let lastWorkstreams = null;

function getTabFromUrl() {
  const p = urlParams();
  const t = (p.get('tab') || '').trim();
  if (t) return t;
  if (window.location.pathname === '/workstreams') return 'workstreams';
  return 'tasks';
}

function setTab(tab) {
  const t = (tab || '').trim() || 'tasks';
  const u = new URL(window.location.href);
  u.searchParams.set('tab', t);
  window.history.replaceState({}, '', u.toString());

  for (const id of ['overview','memory','workstreams','tasks','activity','automations','models','incidents','comms']) {
    const el = document.getElementById(`tab-${id}`);
    const btn = document.getElementById(`tabbtn-${id}`);
    if (el) el.className = (id === t) ? 'tab active' : 'tab';
    if (btn) btn.className = (id === t) ? 'tabbtn active' : 'tabbtn';
  }
}

function fmtAgeSec(ageSec) {
  if (ageSec == null) return 'n/a';
  const s = Math.max(0, Number(ageSec) || 0);
  if (s < 60) return `${Math.round(s)}s`;
  const m = s / 60;
  if (m < 60) return `${Math.round(m)}m`;
  const h = m / 60;
  if (h < 48) return `${Math.round(h)}h`;
  const d = h / 24;
  return `${Math.round(d)}d`;
}

function fmtDurationMs(ms) {
  if (ms == null) return 'n/a';
  const m = Number(ms);
  if (!Number.isFinite(m)) return 'n/a';
  if (m < 1000) return `${Math.round(m)}ms`;
  return `${(m/1000).toFixed(2)}s`;
}

function renderOpsContractPanel(state) {
  const el = document.getElementById('opsContractPanel');
  if (!el) return;
  const oc = (state && state.opsContract && typeof state.opsContract === 'object') ? state.opsContract : null;
  if (!oc) {
    el.innerHTML = `<div class="k">Ops contract status</div><pre style="margin-top:8px;">NO_DATA</pre>`;
    return;
  }

  const required = (oc.requiredEnv && typeof oc.requiredEnv === 'object') ? oc.requiredEnv : {};
  const modelMap = (oc.modelMap && typeof oc.modelMap === 'object') ? oc.modelMap : {};
  const fallback = (oc.fallback && typeof oc.fallback === 'object') ? oc.fallback : {};
  const pressure = (oc.rateLimitPressure && typeof oc.rateLimitPressure === 'object') ? oc.rateLimitPressure : {};

  const missing = Array.isArray(required.missing) ? required.missing : [];
  const missingProviders = Array.isArray(fallback.missingProvidersInUse) ? fallback.missingProvidersInUse : [];

  const envOk = required.ok === true;
  const modelOk = modelMap.valid === true;
  const fallbackOk = fallback.valid === true;
  const pressureLevel = String(pressure.trendLevel || 'UNKNOWN').toUpperCase();

  const badge = (!envOk || !modelOk || !fallbackOk || pressureLevel === 'CRIT')
    ? '<span class="badge blocked">CRIT</span>'
    : ((pressureLevel === 'WARN')
      ? '<span class="badge stuck">WARN</span>'
      : '<span class="badge done">OK</span>');

  const yesNo = (ok) => ok ? 'OK' : 'FAIL';

  const pressureParts = [];
  if (pressure.profile) pressureParts.push(`profile=${pressure.profile}`);
  if (pressure.signals != null) pressureParts.push(`signals=${pressure.signals}`);
  if (pressure.reason) pressureParts.push(`reason=${String(pressure.reason).slice(0, 80)}`);
  if (pressure.samples != null) pressureParts.push(`samples=${pressure.samples}`);

  el.innerHTML = `
    <div class="k">Ops contract status</div>
    <div style="display:flex; gap:8px; align-items:center; margin-top:6px;">${badge}<span class="muted">rate-limit trend=${pressureLevel}</span></div>
    <div class="muted" style="margin-top:8px;">required-env: ${yesNo(envOk)}${missing.length ? ` (missing: ${missing.join(', ')})` : ''}</div>
    <div class="muted" style="margin-top:4px;">model-map validity: ${yesNo(modelOk)}${modelMap.resolvedDefault ? ` (default=${modelMap.resolvedDefault})` : ''}</div>
    <div class="muted" style="margin-top:4px;">fallback validity: ${yesNo(fallbackOk)}${missingProviders.length ? ` (missing providers: ${missingProviders.join(', ')})` : ''}</div>
    <pre style="margin-top:8px; max-height:120px; overflow:auto;">${pressureParts.length ? pressureParts.join('\n') : 'No pressure metrics.'}</pre>
  `;
}

function renderFaosalePanel(state) {
  const el = document.getElementById('faosalePanel');
  if (!el) return;
  const snap = (state && state.faosaleSnapshot && typeof state.faosaleSnapshot === 'object') ? state.faosaleSnapshot : null;
  if (!snap) {
    el.innerHTML = `<div class="k">FAOSale dashboard snapshot</div><pre style="margin-top:8px;">NO_DATA</pre>`;
    return;
  }

  const sale = (snap.sale && typeof snap.sale === 'object') ? snap.sale : {};
  const token = (snap.token && typeof snap.token === 'object') ? snap.token : {};
  const liq = (snap.liquidity && typeof snap.liquidity === 'object') ? snap.liquidity : {};
  const meta = (snap.meta && typeof snap.meta === 'object') ? snap.meta : {};
  const errs = Array.isArray(meta.errors) ? meta.errors : [];
  const stale = !!meta.stale;

  const fmtInt = (v) => {
    if (v == null) return '0';
    const s = String(v);
    return /^\d+$/.test(s) ? s.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : s;
  };
  const summarizeErr = (e) => {
    const src = e && e.source ? e.source : 'source';
    const raw = e && e.message ? String(e.message) : '';
    if (!raw) return `- ${src}: unknown error`;
    const lower = raw.toLowerCase();
    if (lower.includes('execution reverted')) return `- ${src}: execution reverted`;
    return `- ${src}: ${raw.slice(0, 120)}`;
  };

  const refreshed = meta.lastRefreshedAt || 'n/a';
  const hasRefresh = Boolean(meta.lastRefreshedAt);
  const badge = !hasRefresh
    ? '<span class="badge stuck">LOADING</span>'
    : (stale
      ? '<span class="badge blocked">STALE</span>'
      : (errs.length ? '<span class="badge stuck">WARN</span>' : '<span class="badge done">OK</span>'));

  el.innerHTML = `
    <div class="k">FAOSale dashboard snapshot</div>
    <div style="display:flex; gap:8px; align-items:center; margin-top:6px;">${badge}<span class="muted">refreshed: ${refreshed}</span></div>
    <div class="muted" style="margin-top:8px;">phase=${sale.salePhase || 'n/a'} | started=${String(sale.saleStarted)} | token=${token.symbol || 'n/a'} | liquidity=${liq.address || 'n/a'}</div>
    <div class="muted" style="margin-top:4px;">priceRaw=${fmtInt(sale.currentPriceWeiPerTokenRaw || '0')} | raisedRaw=${fmtInt(sale.totalAmountRaisedRaw || '0')} | totalSupplyRaw=${fmtInt(token.totalSupplyRaw || '0')}</div>
    <pre style="margin-top:8px; max-height:180px; overflow:auto;">${errs.length ? errs.slice(0, 6).map(summarizeErr).join('\n') : 'No adapter errors.'}</pre>
  `;
}

function summarizeModelHealth(state) {
  const ms = (state && state.modelsStatus && typeof state.modelsStatus === 'object') ? state.modelsStatus : {};
  const jobs = Array.isArray(state && state.cronJobs) ? state.cronJobs : [];
  const mm = (state && state.modelMismatch && typeof state.modelMismatch === 'object') ? state.modelMismatch : {};
  const mmSummary = (mm && mm.summary && typeof mm.summary === 'object') ? mm.summary : {};
  const mmEvents = Array.isArray(mm.recentEvents) ? mm.recentEvents : [];
  const lines = [];

  if (ms.error) {
    lines.push(`models status error: ${ms.error}`);
  }

  const resolvedDefault = ms.resolvedDefaultModel || ms.resolvedDefault || ms.defaultModel || ms.default ||
    (ms.selected && (ms.selected.resolvedDefault || ms.selected.defaultModel)) || '';
  if (resolvedDefault) lines.push(`resolved default: ${resolvedDefault}`);

  const providers = [];
  if (Array.isArray(ms.providers)) {
    for (const p of ms.providers) providers.push(p);
  } else if (ms.providers && typeof ms.providers === 'object') {
    for (const [name, v] of Object.entries(ms.providers)) {
      providers.push(Object.assign({ provider: name }, v || {}));
    }
  }

  let providersOk = 0;
  let providersBad = 0;
  const badProviders = [];
  for (const p of providers) {
    const name = p.provider || p.name || p.id || 'unknown';
    const ok = (p.ok === true) || (p.authenticated === true) || (p.available === true);
    const bad = (p.ok === false) || (p.authenticated === false) || (p.available === false) || !!p.error;
    if (ok) providersOk += 1;
    if (bad) {
      providersBad += 1;
      badProviders.push(`${name}${p.error ? ` (${String(p.error).slice(0,80)})` : ''}`);
    }
  }
  if (providers.length) {
    lines.push(`providers: ok=${providersOk} bad=${providersBad} total=${providers.length}`);
    if (badProviders.length) lines.push(`bad providers: ${badProviders.slice(0,4).join(', ')}`);
  }

  const keyJobs = jobs.filter(j => {
    const n = String(j.name || '').toLowerCase();
    return n.includes('task worker') || n.includes('progress ping') || n.includes('host safety');
  });
  const missingModel = [];
  const nonFqModel = [];
  for (const j of keyJobs) {
    const model = (j.payload && j.payload.model) ? String(j.payload.model).trim() : '';
    if (!model) missingModel.push(j.name || j.id);
    else if (!model.includes('/')) nonFqModel.push(`${j.name || j.id}:${model}`);
  }
  if (keyJobs.length) {
    lines.push(`key crons with explicit model: ${keyJobs.length - missingModel.length}/${keyJobs.length}`);
  }
  if (missingModel.length) lines.push(`missing model pin: ${missingModel.join(', ')}`);
  if (nonFqModel.length) lines.push(`non-FQ model: ${nonFqModel.join(', ')}`);

  const modelErrJobs = jobs.filter(j => {
    const e = String(j.lastError || '').toLowerCase();
    if (!e) return false;
    return e.includes('model') || e.includes('provider') || e.includes('auth') || e.includes('thrott') || e.includes('rate limit');
  });
  lines.push(`cron jobs with recent model/provider errors: ${modelErrJobs.length}`);
  for (const j of modelErrJobs.slice(0, 6)) {
    lines.push(`- ${j.name || j.id}: ce=${j.consecutiveErrors || 0} err=${String(j.lastError || '').slice(0,120)}`);
  }

  const mmNew = Number(mmSummary.newMismatches || 0) || 0;
  const mmCheckedSessions = Number(mmSummary.checkedSessions || 0) || 0;
  const mmCheckedMessages = Number(mmSummary.checkedMessages || 0) || 0;
  lines.push(`passive mismatch monitor: checkedSessions=${mmCheckedSessions} checkedMessages=${mmCheckedMessages} newMismatches=${mmNew}`);
  for (const ev of mmEvents.slice(-4)) {
    const sk = ev.sessionKey || 'session';
    const exp = [ev.expectedProvider, ev.expectedModel].filter(Boolean).join('/');
    const act = [ev.actualProvider, ev.actualModel].filter(Boolean).join('/');
    lines.push(`- mismatch ${sk}: expected=${exp || 'n/a'} actual=${act || 'n/a'}`);
  }

  const health = {
    severity: (ms.error || missingModel.length || nonFqModel.length || providersBad > 0 || modelErrJobs.length > 0 || mmNew > 0) ? 'warn' : 'ok',
    summary: lines[0] || 'model health nominal',
    lines,
  };
  return health;
}

function modelObservabilityRows(state) {
  const jobs = Array.isArray(state && state.cronJobs) ? state.cronJobs : [];
  return jobs
    .filter(j => {
      const e = String(j.lastError || '').toLowerCase();
      if (!e) return false;
      return e.includes('model') || e.includes('provider') || e.includes('auth') || e.includes('thrott') || e.includes('rate limit') || e.includes('fallback');
    })
    .sort((a, b) => {
      const ae = Number(a.consecutiveErrors || 0);
      const be = Number(b.consecutiveErrors || 0);
      if (be !== ae) return be - ae;
      return Number(a.lastRunAgeSec || 0) - Number(b.lastRunAgeSec || 0);
    })
    .slice(0, 12);
}

function cronStatusBadge(job) {
  const enabled = !!job.enabled;
  const ce = Number(job.consecutiveErrors ?? 0) || 0;
  const st = (job.lastStatus || '').toString();
  if (!enabled) return {txt:'DISABLED', cls:'badge pending'};
  if (ce > 0 || st === 'error' || st === 'timeout') return {txt:'ERROR', cls:'badge blocked'};
  if (st === 'ok') return {txt:'OK', cls:'badge done'};
  if (!st) return {txt:'NEVER', cls:'badge stuck'};
  return {txt:st.toUpperCase(), cls:'badge stuck'};
}


function collectAgentAssignments(state) {
  const out = [];

  if (state && Array.isArray(state.agentAssignments) && state.agentAssignments.length) {
    for (const a of state.agentAssignments) {
      if (!a || typeof a !== "object") continue;
      const taskId = Number(a.taskId);
      if (!Number.isFinite(taskId)) continue;
      const rawSub = Number(a.subTaskId);
      out.push({
        taskId,
        subTaskId: Number.isFinite(rawSub) ? rawSub : null,
        sessionKey: (a.sessionKey || "").toString(),
        label: (a.label || "").toString(),
        agentId: (a.agentId || "").toString(),
        updatedAtMs: Number(a.updatedAtMs || 0) || 0,
      });
    }
    return out;
  }

  const agentMap = (state && state.agentMap && typeof state.agentMap === "object") ? state.agentMap : {};
  for (const key of Object.keys(agentMap || {})) {
    const m = agentMap[key] || {};
    const taskId = Number(m.taskId || key);
    if (!Number.isFinite(taskId)) continue;

    const arr = Array.isArray(m.assignments) && m.assignments.length ? m.assignments : [m];
    for (const a of arr) {
      const rawSub = Number((a && a.subTaskId != null) ? a.subTaskId : (m.subTaskId != null ? m.subTaskId : NaN));
      out.push({
        taskId,
        subTaskId: Number.isFinite(rawSub) ? rawSub : null,
        sessionKey: ((a && a.sessionKey) || m.sessionKey || "").toString(),
        label: ((a && a.label) || m.label || "").toString(),
        agentId: ((a && a.agentId) || m.agentId || "").toString(),
        updatedAtMs: Number(((a && a.updatedAtMs) || m.updatedAtMs || 0)) || 0,
      });
    }
  }
  return out;
}

function renderOwnershipMatrix(state) {
  const rowsEl = document.getElementById('ownershipRows');
  const metaEl = document.getElementById('ownershipMeta');
  const agentSel = document.getElementById('owner_agent');
  const statusSel = document.getElementById('owner_status');
  if (!rowsEl || !metaEl) return;

  const tasks = Array.isArray(state && state.tasks) ? state.tasks : [];
  const byTaskId = new Map(tasks.map(t => [Number(t && t.id), t || {}]));
  const assignments = collectAgentAssignments(state || {});

  const agents = Array.from(new Set(assignments.map(a => (a.agentId || '').trim()).filter(Boolean))).sort();
  if (agentSel) {
    const current = (agentSel.value || '').trim();
    agentSel.innerHTML = `<option value="">all</option>${agents.map(a => `<option value="${a}">${a}</option>`).join('')}`;
    if (current && agents.includes(current)) agentSel.value = current;
    agentSel.onchange = () => renderOwnershipMatrix(lastState || state);
  }
  if (statusSel) statusSel.onchange = () => renderOwnershipMatrix(lastState || state);

  const wantAgent = (agentSel ? (agentSel.value || '').trim() : '');
  const wantStatus = (statusSel ? (statusSel.value || '').trim().toLowerCase() : '');

  const lines = [];
  let shown = 0;
  const sorted = assignments.slice().sort((a, b) => {
    if ((a.taskId || 0) !== (b.taskId || 0)) return (a.taskId || 0) - (b.taskId || 0);
    return Number(a.subTaskId || 0) - Number(b.subTaskId || 0);
  });

  for (const a of sorted) {
    const task = byTaskId.get(Number(a.taskId)) || {};
    const st = (task.status || 'pending').toString().toLowerCase();
    if (wantAgent && (a.agentId || '') !== wantAgent) continue;
    if (wantStatus && st !== wantStatus) continue;
    const lane = a.subTaskId != null ? `T${a.subTaskId}` : 'T?';
    const ts = a.updatedAtMs ? new Date(a.updatedAtMs).toISOString().replace('T', ' ').slice(0, 19) + 'Z' : 'n/a';
    const label = (a.label || a.sessionKey || '').toString();
    lines.push(`${(a.agentId || 'agent').padEnd(12)} | T${a.taskId} -> ${lane.padEnd(5)} | ${(st || 'n/a').padEnd(11)} | ${ts} | ${label}`);
    shown += 1;
  }

  metaEl.textContent = `Assignments: ${shown}/${assignments.length}`;
  rowsEl.textContent = lines.length ? lines.join('\n') : 'NO_DATA';
}

function renderCronTable(jobs) {
  const body = document.getElementById('cronTableBody');
  if (!body) return;
  body.innerHTML = '';

  const qEl = document.getElementById('cron_q');
  const fEl = document.getElementById('cron_filter');
  const q = ((qEl ? qEl.value : '') || '').trim().toLowerCase();
  const filter = ((fEl ? fEl.value : '') || '').trim();

  const items = Array.isArray(jobs) ? jobs.slice() : [];
  const filtered = [];
  for (const j of items) {
    const name = (j.name || j.id || '').toString();
    const hay = `${name} ${j.id || ''} ${j.cadence || ''}`.toLowerCase();
    if (q && !hay.includes(q)) continue;

    const ce = Number(j.consecutiveErrors ?? 0) || 0;
    const enabled = !!j.enabled;
    if (filter === 'errors' && ce <= 0) continue;
    if (filter === 'enabled' && !enabled) continue;
    if (filter === 'disabled' && enabled) continue;

    filtered.push(j);
  }

  filtered.sort((a,b) => {
    const ceA = Number(a.consecutiveErrors ?? 0) || 0;
    const ceB = Number(b.consecutiveErrors ?? 0) || 0;
    if (ceB !== ceA) return ceB - ceA;

    const sa = cronStatusBadge(a).txt;
    const sb = cronStatusBadge(b).txt;
    const rank = (x) => (x === 'ERROR' ? 0 : (x === 'WARN' ? 1 : (x === 'NEVER' ? 2 : (x === 'OK' ? 3 : 4))));
    const ra = rank(sa);
    const rb = rank(sb);
    if (ra !== rb) return ra - rb;

    const ageA = Number(a.lastRunAgeSec ?? -1);
    const ageB = Number(b.lastRunAgeSec ?? -1);
    return ageB - ageA;
  });

  for (const j of filtered) {
    const tr = document.createElement('tr');
    const enabled = !!j.enabled;
    const cadence = (j.cadence || '').toString();
    const lastAgo = fmtAgeSec(j.lastRunAgeSec);
    const nextIn = (j.nextRunInSec != null && j.nextRunInSec >= 0) ? fmtAgeSec(j.nextRunInSec) : 'n/a';
    const dur = fmtDurationMs(j.lastDurationMs);
    const ce = Number(j.consecutiveErrors ?? 0) || 0;
    const st = cronStatusBadge(j);
    const timeout = (j.payload && j.payload.timeoutSeconds != null) ? `${j.payload.timeoutSeconds}s` : 'n/a';
    const model = (j.payload && j.payload.model) ? j.payload.model : '';

    const raw = JSON.stringify({
      id: j.id,
      name: j.name,
      enabled: j.enabled,
      schedule: j.schedule,
      payload: j.payload,
      state: j.state,
      delivery: j.delivery,
    }, null, 2);

    tr.innerHTML = `
      <td style="min-width:220px">${(j.name || j.id || '')}</td>
      <td>${enabled ? '<span class="badge done">yes</span>' : '<span class="badge pending">no</span>'}</td>
      <td>${cadence}</td>
      <td>${lastAgo}</td>
      <td>${dur}</td>
      <td><span class="${st.cls}">${st.txt}</span></td>
      <td>${ce}</td>
      <td>${nextIn}</td>
      <td>${timeout}</td>
      <td style="font-size:12px">${model}</td>
      <td>
        <details>
          <summary>raw</summary>
          <pre style="max-height:220px; overflow:auto">${raw}</pre>
        </details>
      </td>
    `;
    body.appendChild(tr);
  }
}

function readActivityFiltersFromUrl() {
  const p = urlParams();
  const kind = (p.get('kind') || '').trim();
  const task = (p.get('task') || '').trim();
  const since = (p.get('since') || '').trim();
  const until = (p.get('until') || '').trim();
  const fk = document.getElementById('f_kind');
  const ft = document.getElementById('f_task');
  const fs = document.getElementById('f_since');
  const fu = document.getElementById('f_until');
  if (fk) fk.value = kind;
  if (ft) ft.value = task;
  if (fs) fs.value = since;
  if (fu) fu.value = until;
}

function readTaskFiltersFromUrl() {
  const p = urlParams();
  const q = (p.get('q') || '').trim();
  const status = (p.get('status') || '').trim();
  const prio = (p.get('prio') || '').trim();
  const tq = document.getElementById('task_q');
  const ts = document.getElementById('task_status');
  const tp = document.getElementById('task_prio');
  if (tq) tq.value = q;
  if (ts) ts.value = status;
  if (tp) tp.value = prio;
}

function applyTaskFilters() {
  const tq = document.getElementById('task_q');
  const ts = document.getElementById('task_status');
  const tp = document.getElementById('task_prio');
  const u = new URL(window.location.href);
  const q = ((tq ? tq.value : '') || '').trim();
  const status = ((ts ? ts.value : (u.searchParams.get('status') || '')) || '').trim();
  const prio = ((tp ? tp.value : (u.searchParams.get('prio') || '')) || '').trim();
  if (q) u.searchParams.set('q', q); else u.searchParams.delete('q');
  if (status) u.searchParams.set('status', status); else u.searchParams.delete('status');
  if (prio) u.searchParams.set('prio', prio); else u.searchParams.delete('prio');
  window.history.replaceState({}, '', u.toString());
  load();
}

function clearTaskFilters() {
  const u = new URL(window.location.href);
  u.searchParams.delete('q');
  u.searchParams.delete('status');
  u.searchParams.delete('prio');
  window.history.replaceState({}, '', u.toString());
  readTaskFiltersFromUrl();
  load();
}

function setTaskStatusFilter(status) {
  const ts = document.getElementById('task_status');
  setTab('tasks');
  if (ts) {
    ts.value = status || '';
    applyTaskFilters();
    return;
  }
  const u = new URL(window.location.href);
  u.searchParams.set('tab', 'tasks');
  if (status) u.searchParams.set('status', status); else u.searchParams.delete('status');
  window.history.replaceState({}, '', u.toString());
  load();
}

function renderStatusCountCards(countsMap) {
  const c = countsMap || {};
  const active = (((urlParams().get('status') || '').trim()).toLowerCase());
  const items = ALLOWED_STATUSES.map(s => [s, c[s] ?? 0]).filter(([key, v]) => v > 0 || key === active);
  return `
    <div class="row">
      ${items.map(([key, value]) => {
        const isActive = active === key;
        const border = isActive ? '2px solid #111827' : '1px solid #ddd';
        const bg = isActive ? '#f9fafb' : '#fff';
        const toggle = isActive ? '' : key;
        return `<a class="card" href="#" onclick="event.preventDefault(); setTaskStatusFilter('${toggle}')" style="text-decoration:none; color: inherit; cursor:pointer; text-align:left; min-width:130px; display:block; background:${bg}; border:${border};"><div class="k">${key}</div><div class="v">${value}</div></a>`;
      }).join('')}
    </div>`;
}

function applyActivityFilters() {
  const fk = document.getElementById('f_kind');
  const ft = document.getElementById('f_task');
  const fs = document.getElementById('f_since');
  const fu = document.getElementById('f_until');
  const kind = ((fk ? fk.value : '') || '').trim();
  const task = ((ft ? ft.value : '') || '').trim();
  const since = ((fs ? fs.value : '') || '').trim();
  const until = ((fu ? fu.value : '') || '').trim();
  const u = new URL(window.location.href);
  if (kind) u.searchParams.set('kind', kind); else u.searchParams.delete('kind');
  if (task) u.searchParams.set('task', task); else u.searchParams.delete('task');
  if (since) u.searchParams.set('since', since); else u.searchParams.delete('since');
  if (until) u.searchParams.set('until', until); else u.searchParams.delete('until');
  window.history.replaceState({}, '', u.toString());
  load();
}

function clearActivityFilters() {
  const u = new URL(window.location.href);
  u.searchParams.delete('kind');
  u.searchParams.delete('task');
  u.searchParams.delete('since');
  u.searchParams.delete('until');
  window.history.replaceState({}, '', u.toString());
  readActivityFiltersFromUrl();
  readTaskFiltersFromUrl();
  load();
}

function renderActivity(events) {
  const el = document.getElementById('activity');
  if (!el) return;

  const fk = document.getElementById('f_kind');
  const ft = document.getElementById('f_task');
  const fs = document.getElementById('f_since');
  const fu = document.getElementById('f_until');
  const wantKind = ((fk ? fk.value : '') || '').trim();
  const wantTask = ((ft ? ft.value : '') || '').trim().toUpperCase();
  const wantSince = ((fs ? fs.value : '') || '').trim(); // YYYY-MM-DD
  const wantUntil = ((fu ? fu.value : '') || '').trim(); // YYYY-MM-DD

  const rows = [];
  for (const e of (events || [])) {
    const kind = (e.kind || '').toString();
    const task = (e.task || '').toString().toUpperCase();
    const ts = (e.ts || '').toString();
    const day = ts ? ts.slice(0, 10) : '';

    if (wantKind && kind !== wantKind) continue;
    if (wantTask && task !== wantTask) continue;
    if (wantSince && day && day < wantSince) continue;
    if (wantUntil && day && day > wantUntil) continue;

    const actor = (e.actorType || '').toString();
    const actorTag = actor ? ` actor=${actor}` : '';
    if (kind === 'status') {
      rows.push(`${e.ts || ''} | ${e.task || ''} | status: ${e.from || ''} -> ${e.to || ''}${actorTag} | by: ${e.by || ''}`);
    } else if (kind === 'note') {
      rows.push(`${e.ts || ''} | ${e.task || ''} | note: ${(e.note || '').toString().replace(/\\n/g,' ')}${actorTag}`);
    } else if (kind === 'tasklog') {
      const bits = [];
      if (e.action) bits.push(`action=${e.action}`);
      if (e.status) bits.push(`status=${e.status}`);
      if (e.blocker && e.blocker !== 'none') bits.push(`blocker=${e.blocker}`);
      if (actor) bits.push(`actor=${actor}`);
      rows.push(`${e.ts || ''} | ${e.task || ''} | tasklog: ${bits.join(' ')} | ${(e.evidence || '').toString().replace(/\\n/g,' ')}`);
    } else if (kind === 'cron') {
      const st = e.status || '';
      const dur = (e.durationMs != null) ? `${e.durationMs}ms` : '';
      const ce = (e.consecutiveErrors != null) ? `ce=${e.consecutiveErrors}` : '';
      const err = e.error ? ` err=${(e.error || '').toString().slice(0, 160)}` : '';
      rows.push(`${e.ts || ''} | cron:${e.cron || ''} | ${st} ${dur} ${ce}${actorTag}${err}`.trim());
    } else if (kind === 'session') {
      const lbl = e.label || e.sessionKey || '';
      const k2 = e.lastEventKind ? ` kind=${e.lastEventKind}` : '';
      const age = (e.ageSec != null) ? ` age=${e.ageSec}s` : '';
      rows.push(`${e.ts || ''} | session:${e.agent || ''} | ${lbl}${k2}${age}${actorTag}`);
    } else {
      rows.push(`${e.ts || ''} | ${JSON.stringify(e)}`);
    }
  }

  el.textContent = rows.slice(-120).join('\\n') || 'NO_EVENTS';
}

async function load() {
  const res = await fetch('/api/state.json', {cache: 'no-store'});
  const s = await res.json();
  lastState = s;
  document.getElementById('meta').textContent = s.generatedAt || '';

  // Update canonical status list from server
  if (Array.isArray(s.allowedStatuses) && s.allowedStatuses.length) {
    ALLOWED_STATUSES = s.allowedStatuses;
    // Populate any status dropdowns that are server-driven
    for (const selId of ['owner_status', 'task_status']) {
      const sel = document.getElementById(selId);
      if (sel && sel.options.length <= 1) {
        for (const st of ALLOWED_STATUSES) {
          const opt = document.createElement('option');
          opt.value = st;
          opt.textContent = st;
          sel.appendChild(opt);
        }
      }
    }
  }
  readTaskFiltersFromUrl();

  // If server says auth is required, show token box.
  if (s.authRequired) {
    const wrap = document.getElementById('tokenWrap');
    if (wrap) wrap.style.display = 'block';
    const el = document.getElementById('token');
    if (el && !el.value) el.value = getToken();
  }

  const c = s.counts || {};
  const counts = document.getElementById('counts');
  const countsHtml = renderStatusCountCards(c);
  const pauseNewTasks = !!s.pauseNewTasks;
  if (counts) {
    counts.innerHTML = countsHtml + `
      <div class="muted" style="margin-top:10px;">AUTO START NEW TASKS: <span class="${pauseNewTasks ? 'badge blocked' : 'badge done'}">${pauseNewTasks ? 'PAUSED' : 'ENABLED'}</span></div>
    `;
  }
  const taskCounts = document.getElementById('taskCounts');
  if (taskCounts) taskCounts.innerHTML = countsHtml;

  try {
    const ws = await fetch('/api/workstreams', {cache: 'no-store'});
    const wsj = await ws.json();
    lastWorkstreams = ws.ok ? wsj : null;
    renderWorkstreamsPanel(wsj);
  } catch (e) {
    lastWorkstreams = null;
    renderWorkstreamsPanel(null);
  }

  try {
    const wfr = await fetch('/api/workflows', {cache: 'no-store'});
    const wfj = await wfr.json();
    renderWorkflowsPanel(wfj);
  } catch (e) {
    renderWorkflowsPanel(null);
  }

  renderOpsContractPanel(s || {});
  renderFaosalePanel(s || {});

  try {
    const rr = await fetch('/api/runs/latest?limit=24', {cache: 'no-store'});
    const rj = await rr.json();
    renderLatestRunsPanel((rj && rj.runs) || []);
  } catch (e) {
    renderLatestRunsPanel([]);
  }

  try {
    const kr = await fetch('/api/worker-kicks/latest?limit=24', {cache: 'no-store'});
    const kj = await kr.json();
    renderLatestKickPanel((kj && kj.kicks) || []);
  } catch (e) {
    renderLatestKickPanel([]);
  }

  const hh = s.hostHealth || {};
  const findings = Array.isArray(hh.findings) ? hh.findings : [];
  const level = findings.find(f => (f.level || '') === 'CRITICAL') ? 'CRITICAL'
    : (findings.find(f => (f.level || '') === 'WARN') ? 'WARN' : 'CLEAR');
  const hostHealth = document.getElementById('hostHealth');
  const levelClass = level === 'CLEAR' ? 'badge done' : (level === 'WARN' ? 'badge stuck' : 'badge blocked');
  const details = findings.slice(0, 5).map(f => `- ${f.level}: ${f.code} ${f.message}`).join('\\n');
  hostHealth.innerHTML = `
    <div class="k">Host health probes</div>
    <div style="display:flex; gap:10px; align-items:center; margin-top:4px;">
      <span class="${levelClass}">${level}</span>
      <span class="muted">ts: ${hh.ts || 'n/a'}</span>
    </div>
    <div class="muted" style="margin-top:8px;">disk used: ${((hh.disk && hh.disk.usedPct != null) ? hh.disk.usedPct : 'n/a')}% · mem avail: ${((hh.mem && hh.mem.memAvailablePct != null) ? hh.mem.memAvailablePct : 'n/a')}% · findings: ${findings.length}</div>
    <pre style="margin-top:10px;">${details || 'NO_FINDINGS'}</pre>
  `;

  // LLM usage panel (best-effort)
  try {
    const u = s.llmUsage || {};
    const today = u.today || null;
    const el = document.getElementById('llmUsage');
    if (el) {
      if (!today || !today.deltas) {
        el.innerHTML = `<div class="k">LLM usage (today)</div><pre style="margin-top:10px;">NO_DATA</pre>`;
      } else {
        const deltas = today.deltas || {};
        const items = [];
        for (const k of Object.keys(deltas)) {
          const v = deltas[k] || {};
          items.push({ key: k, input: v.input || 0, output: v.output || 0, total: v.total || 0 });
        }
        items.sort((a,b) => (b.total - a.total) || (b.input - a.input) || (b.output - a.output) || a.key.localeCompare(b.key));

        const lines = [];
        lines.push(`day: ${today.day || 'n/a'}`);
        if (today.firstTs || today.lastTs) lines.push(`window: ${(today.firstTs || 'n/a')} -> ${(today.lastTs || 'n/a')}`);
        lines.push('');
        lines.push(`model::source                     input      output       total`);
        lines.push('-'.repeat(64));
        for (const it of items.slice(0, 24)) {
          const name = (it.key || '').toString().slice(0, 30).padEnd(30, ' ');
          const inp = ('' + it.input).padStart(10, ' ');
          const outp = ('' + it.output).padStart(10, ' ');
          const tot = ('' + it.total).padStart(10, ' ');
          lines.push(`${name} ${inp} ${outp} ${tot}`);
        }
        if (items.length > 24) lines.push(`\n(+${items.length - 24} more…)`);

        el.innerHTML = `<div class="k">LLM usage (today deltas)</div><pre style="margin-top:10px; max-height: 260px; overflow:auto;">${lines.join('\n')}</pre>`;
      }
    }
  } catch (e) {}

  // Concurrency / utilization panel
  try {
    const c = s.concurrency || {};
    const settings = c.settings || {};
    const active = Array.isArray(c.activeCrons) ? c.activeCrons : [];
    const subs = Array.isArray(c.recentSubagentWrites) ? c.recentSubagentWrites : [];
    const agentMap = (s.agentMap && typeof s.agentMap === 'object') ? s.agentMap : {};
    const tasks = Array.isArray(s.tasks) ? s.tasks : [];
    const assignments = collectAgentAssignments(s || {});
    const alert = c.alert || null;

    const conc = document.getElementById('concurrency');
    if (conc) {
      const max = Number(settings.maxConcurrent != null ? settings.maxConcurrent : 0) || 0;
      const lines = [];

      const sl = (s.shadowLanes && typeof s.shadowLanes === 'object') ? s.shadowLanes : null;
      const activeLanes = Array.isArray(sl && sl.active) ? sl.active : [];
      const queuedLanes = Array.isArray(sl && sl.runnable) ? sl.runnable : [];
      const blockedLanes = Array.isArray(sl && sl.blocked) ? sl.blocked : [];
      const backlogLanes = Array.isArray(sl && sl.backlog) ? sl.backlog : [];

      const laneLabel = (x) => {
        const id = Number(x && x.taskId);
        const title = (x && x.title) ? String(x.title) : '';
        const short = title.length > 64 ? `${title.slice(0, 64)}…` : title;
        return Number.isFinite(id) ? `T${id}${short ? ` (${short})` : ''}` : 'EMPTY';
      };

      lines.push(`LANES: ${activeLanes.length}/${max || 'n/a'} active`);
      lines.push('');
      if (max > 0) {
        for (let i = 0; i < max; i++) {
          const cur = activeLanes[i];
          if (cur) lines.push(`Lane ${i+1}: ACTIVE  ${laneLabel(cur)}`);
          else lines.push(`Lane ${i+1}: EMPTY   —`);
        }
      } else {
        lines.push('Lane capacity unknown (maxConcurrent not set).');
      }

      lines.push('');
      lines.push(`Queue:   ${queuedLanes.length} pending`);
      lines.push(`Blocked: ${blockedLanes.length}`);
      lines.push(`Backlog: ${backlogLanes.length}`);

      if (queuedLanes.length) {
        lines.push('');
        lines.push('Next up:');
        for (const q of queuedLanes.slice(0, 6)) lines.push(`- ${laneLabel(q)}`);
      }

      lines.push('');
      lines.push(`Active cron runs: ${active.length}`);

      conc.innerHTML = `
        <div class="k">Concurrency / utilization</div>
        <pre style="margin-top:10px; font-size:13px; line-height:1.5">${(lines.join('\n') || 'NO_DATA')}</pre>
      `;
    }
  } catch (e) {}

  // Automations: cron table + telemetry summary (best-effort)
  try {
    renderCronTable(s.cronJobs || []);
    const qEl = document.getElementById('cron_q');
    const fEl = document.getElementById('cron_filter');
    if (qEl) qEl.oninput = () => renderCronTable((lastState && lastState.cronJobs) || []);
    if (fEl) fEl.onchange = () => renderCronTable((lastState && lastState.cronJobs) || []);

    const tel = s.cronTelemetry || {};
    const tsum = tel.summary || {};
    const tjobs = Array.isArray(tel.jobs) ? tel.jobs : [];
    const topErr = tjobs.filter(j => (Number(j.consecutiveErrors || 0) > 0) || ['error','timeout','failed'].includes(String(j.lastStatus || '').toLowerCase())).slice(0, 8);
    const lines = [];
    lines.push(`generatedAt=${tel.generatedAt || 'n/a'}`);
    lines.push(`jobs=${tsum.jobs ?? 0} enabled=${tsum.enabled ?? 0} erroring=${tsum.erroring ?? 0} maxConsecutiveErrors=${tsum.maxConsecutiveErrors ?? 0}`);
    if (topErr.length) {
      lines.push('');
      lines.push('top erroring jobs:');
      for (const j of topErr) {
        lines.push(`- ${j.name || j.id}: status=${j.lastStatus || 'n/a'} ce=${j.consecutiveErrors || 0} dur=${j.lastDurationMs ?? 'n/a'}ms age=${fmtAgeSec(j.lastRunAgeSec)} err=${(j.lastError || '').toString().slice(0,120)}`);
      }
    }

    const br = s.browserRelayHealth || null;
    if (br) {
      lines.push('');
      lines.push('browser relay auth:');
      lines.push(`- ok=${!!br.ok} mismatch=${!!br.mismatch} note=${br.note || 'n/a'} gateway=${br.gatewayTokenPrefix || ''} operator=${br.operatorTokenPrefix || ''}`);
    }

    const ds = (s.dashboardSlo && typeof s.dashboardSlo === 'object') ? s.dashboardSlo : null;
    if (ds) {
      const o24 = (ds.overall && ds.overall['24h']) ? ds.overall['24h'] : {};
      const o7 = (ds.overall && ds.overall['7d']) ? ds.overall['7d'] : {};
      lines.push('');
      lines.push('dashboard slo:');
      lines.push(`- 24h status=${o24.status || 'NO_DATA'} uptime=${o24.uptimePct ?? 'n/a'}% err=${o24.errorRatePct ?? 'n/a'}% p95=${o24.p95LatencyMs ?? 'n/a'}ms samples=${o24.samples ?? 0}`);
      lines.push(`- 7d  status=${o7.status || 'NO_DATA'} uptime=${o7.uptimePct ?? 'n/a'}% err=${o7.errorRatePct ?? 'n/a'}% p95=${o7.p95LatencyMs ?? 'n/a'}ms samples=${o7.samples ?? 0}`);
    }

    const telEl = document.getElementById('cronTelemetry');
    if (telEl) telEl.textContent = lines.join('\n') || 'NO_DATA';
  } catch (e) {}

  try {
    const mh = summarizeModelHealth(s || {});
    const b = document.getElementById('modelHealthBanner');
    if (b) {
      const cls = mh.severity === 'ok' ? 'badge done' : 'badge blocked';
      const txt = mh.severity === 'ok' ? 'MODEL_HEALTH_OK' : 'MODEL_HEALTH_WARN';
      b.innerHTML = `
        <div class="k">Model health</div>
        <div style="display:flex; gap:10px; align-items:center; margin-top:4px;">
          <span class="${cls}">${txt}</span>
          <span class="muted">based on models status + cron errors</span>
        </div>
        <pre style="margin-top:10px; max-height: 220px; overflow:auto">${(mh.lines || []).join('\n') || 'NO_DATA'}</pre>
      `;
    }
    const mo = document.getElementById('modelObservability');
    if (mo) {
      mo.textContent = (mh.lines || []).join('\n') || 'NO_DATA';
    }

    const mob = document.getElementById('modelObservabilityTableBody');
    if (mob) {
      const rows = modelObservabilityRows(s || {});
      if (!rows.length) {
        mob.innerHTML = '<tr><td colspan="5" class="muted">No recent model/provider/fallback errors.</td></tr>';
      } else {
        mob.innerHTML = rows.map(j => `
          <tr>
            <td>${j.name || j.id || 'unknown'}</td>
            <td>${(j.lastStatus || 'n/a').toString().slice(0, 12)}</td>
            <td>${Number(j.consecutiveErrors || 0)}</td>
            <td>${fmtAgeSec(j.lastRunAgeSec)}</td>
            <td style="max-width:360px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap" title="${String(j.lastError || '').replace(/"/g, '&quot;')}">${String(j.lastError || '').slice(0, 140)}</td>
          </tr>
        `).join('');
      }
    }
  } catch (e) {}

  try {
    const inc = (s.incidents || '').toString();
    const el = document.getElementById('incidents');
    if (el) el.textContent = inc || 'NO_DATA';
  } catch (e) {}

  try {
    const ss = (s.sessions && s.sessions.agents) ? s.sessions.agents : {};

    // Populate agent dropdown (persisted in URL as ?sess=agent)
    const p = urlParams();
    const wantAgent = (p.get('sess') || '').trim();
    const sel = document.getElementById('sess_agent');
    if (sel) {
      const agents = Object.keys(ss).sort();
      // Rebuild options each refresh (small) to stay in sync.
      sel.innerHTML = '<option value="">all</option>' + agents.map(a => {
        const s = (a === wantAgent) ? 'selected' : '';
        return `<option value="${a}" ${s}>${a}</option>`;
      }).join('');
      sel.onchange = () => {
        const u = new URL(window.location.href);
        const v = (sel.value || '').trim();
        if (v) u.searchParams.set('sess', v); else u.searchParams.delete('sess');
        window.history.replaceState({}, '', u.toString());
        load();
      };
    }

    const lines = [];
    const clickable = [];
    for (const agent of Object.keys(ss)) {
      if (wantAgent && agent !== wantAgent) continue;
      const info = ss[agent] || {};
      const items = Array.isArray(info.items) ? info.items : [];
      if (!items.length) continue;
      lines.push(`${agent} (${items.length}/${info.count ?? items.length})`);
      for (const it of items.slice(0, 6)) {
        const age = it.ageSec != null ? `${it.ageSec}s` : 'n/a';
        const lbl = (it.label || it.sessionKey || '').toString();
        const model = it.model ? ` ${it.model}` : '';
        const sz = it.fileSizeBytes != null ? ` size=${it.fileSizeBytes}` : '';
        const tag = (it.tag || (Array.isArray(it.tags) && it.tags[0]) || '');
        const tagTxt = tag ? ` tag=${tag}` : '';
        const kind = it.lastEventKind ? ` kind=${it.lastEventKind}` : '';
        const ts = it.lastEventTs ? ` ts=${(it.lastEventTs || '').toString().slice(0, 19)}` : '';
        const key = (it.sessionKey || '').toString();
        lines.push(`  - age=${age}${model} ${lbl}${tagTxt}${sz}${kind}${ts}`);
        if (key) clickable.push({ key, tag, label: lbl });
      }
    }
    const el = document.getElementById('sessions');
    if (el) {
      el.textContent = lines.join('\n') || 'NO_SESSIONS';
      el.onclick = () => {
        const raw = window.prompt('Paste sessionKey to tag (or copy from line):');
        if (!raw) return;
        const key = raw.trim();
        if (!key) return;
        const found = clickable.find(x => x.key === key);
        pickSessionTagFields(key, found ? (found.tag || '') : '');
      };
    }
  } catch (e) {}

  renderOwnershipMatrix(s || {});

  const tbody = document.getElementById('tasks');
  tbody.innerHTML = '';

  const tq = document.getElementById('task_q');
  const ts = document.getElementById('task_status');
  const tp = document.getElementById('task_prio');
  const p = urlParams();
  const wantQ = (((tq ? tq.value : (p.get('q') || '')) || '').trim()).toLowerCase();
  const wantStatus = (((ts ? ts.value : (p.get('status') || '')) || '').trim()).toLowerCase();
  const wantPrio = (((tp ? tp.value : (p.get('prio') || '')) || '').trim()).toLowerCase();

  const tasks = [];
  const selectedTaskId = getSelectedTaskId();
  for (const t of (s.tasks || [])) {
    const id = (t.id ?? '').toString();
    const title = (t.title || '').toString();
    const status = (t.status || 'pending').toString().toLowerCase();
    const prio = (t.priority || '').toString().toLowerCase();

    // UX rule: once search text is present, search across all statuses.
    // Keep priority filter active unless explicitly changed.
    if (!wantQ && wantStatus && status !== wantStatus) continue;
    if (wantPrio && prio !== wantPrio) continue;
    if (wantQ) {
      const assignee = (t.assignee || t.activeAgent || '').toString();
      const reviewer = (t.reviewer || '').toString();
      const phase = (t.phase || '').toString();
      const condition = (t.condition || '').toString();
      const terminal = (t.terminal || '').toString();
      const hay = `T${id} ${id} ${title} ${status} ${prio} ${assignee} ${reviewer} ${phase} ${condition} ${terminal}`.toLowerCase();
      if (!hay.includes(wantQ)) continue;
    }
    tasks.push(t);
  }

  const statusRank = Object.fromEntries(ALLOWED_STATUSES.map((s, i) => [s, i]));
  const prioRank = { 'high': 0, 'medium': 1, 'low': 2 };

  // Default Tasks view: prioritize next pending high-priority tasks first.
  // If user applies filters/search, keep same deterministic order.
  tasks.sort((a, b) => {
    const as = (a.status || 'pending').toString().toLowerCase();
    const bs = (b.status || 'pending').toString().toLowerCase();
    const ap = (a.priority || '').toString().toLowerCase();
    const bp = (b.priority || '').toString().toLowerCase();

    const sr = (statusRank[as] ?? 99) - (statusRank[bs] ?? 99);
    if (sr !== 0) return sr;

    const pr = (prioRank[ap] ?? 99) - (prioRank[bp] ?? 99);
    if (pr !== 0) return pr;

    return (Number(a.id) || 0) - (Number(b.id) || 0);
  });

  const taskAssignmentsByTaskId = new Map();
  for (const a of collectAgentAssignments(s || {})) {
    const taskId = Number(a && a.taskId);
    if (!Number.isFinite(taskId)) continue;
    const rows = taskAssignmentsByTaskId.get(taskId) || [];
    rows.push(a);
    taskAssignmentsByTaskId.set(taskId, rows);
  }

  for (const t of tasks) {
    const id = t.id;
    const status = t.status || 'pending';
    const tr = document.createElement('tr');
    if (Number(id) === Number(selectedTaskId)) {
      tr.style.outline = '2px solid #2563eb';
      tr.style.outlineOffset = '-2px';
      tr.style.background = '#eff6ff';
    }
    tr.style.cursor = 'pointer';
    tr.onclick = (ev) => {
      const target = ev.target;
      if (target && (target.closest('button') || target.closest('textarea') || target.closest('select'))) return;
      setSelectedTaskId(id);
      renderTaskDetail(t);
      load();
    };

    const opts = ALLOWED_STATUSES.map(x => {
      const sel = x === status ? 'selected' : '';
      return `<option value="${x}" ${sel}>${x}</option>`;
    }).join('');

    const lastLog = (t.taskLogLastAtMs != null) ? new Date(t.taskLogLastAtMs).toISOString().slice(0,19)+'Z' : '';
    const ageSec = (t.taskLogAgeSec != null) ? `${t.taskLogAgeSec}s` : '';
    const warn = t.noRecentTaskLog ? ` <span style="color:#b45309; font-weight:600;">NO_RECENT_LOG</span>` : '';
    const warnMeta = t.noRecentTaskLog ? `<div style="font-size:12px; color:#b45309; margin-top:4px;">lastLog=${lastLog || 'none'} age=${ageSec || 'n/a'}</div>` : '';
    const taskAssignments = taskAssignmentsByTaskId.get(Number(id)) || [];
    const assignmentMeta = taskAssignments.length
      ? `<div style="font-size:12px; color:#334155; margin-top:4px;">agents=${taskAssignments
          .slice()
          .sort((a, b) => (Number(a.subTaskId || 0) - Number(b.subTaskId || 0)) || String(a.agentId || '').localeCompare(String(b.agentId || '')))
          .map((a) => {
            const lane = (a.subTaskId != null && Number.isFinite(Number(a.subTaskId))) ? `T${Number(a.subTaskId)}` : 'T?';
            const agent = (a.agentId || 'agent').toString();
            return `${lane}:${agent}`;
          })
          .join(', ')}</div>`
      : '';

    const returnTo = encodeURIComponent(window.location.pathname + window.location.search);
    tr.innerHTML = `
      <td><a href="/tasks/${id}?from=${returnTo}" onclick="event.stopPropagation()">${id}</a></td>
      <td><a href="/tasks/${id}?from=${returnTo}" onclick="event.stopPropagation()">${t.title}</a></td>
      <td>
        <div style="display:flex; gap:8px; align-items:center;">
          <span class="${badgeClass(status)}">${status}</span>${warn}
        </div>
        ${warnMeta}${assignmentMeta}
      </td>
      <td>${t.priority || ''}</td>
      <td>
        <div class="controls" style="margin-bottom:6px; flex-wrap:wrap; align-items:flex-start;">
          <a href="/tasks/${id}?from=${returnTo}" onclick="event.stopPropagation()">Open /tasks/${id}</a>
          <select id="status-${id}" style="max-width:160px;">${opts}</select>
          <button class="primary" onclick="setStatus(${id})">Set status</button>
          <button onclick="copyAiContext(${id})">Copy AI context</button>
          <button onclick="openRelatedFiles(${id})">Open related files</button>
          <button onclick="fillBlockTemplate(${id})">Block template</button>
          <button onclick="fillSplitTemplate(${id})">Split template</button>
        </div>
        <textarea id="note-${id}" rows="2" placeholder="Use Block/Split helpers, then click Add note"></textarea>
        <div class="controls" style="margin-top:6px; justify-content:flex-end;">
          <button onclick="addNote(${id})">Add note</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  }

  const allTasks = Array.isArray(s.tasks) ? s.tasks : [];
  const selectedFromFiltered = tasks.find(t => Number(t.id) === Number(selectedTaskId)) || null;
  const selectedFromAll = allTasks.find(t => Number(t.id) === Number(selectedTaskId)) || null;
  const selectedTask = selectedFromFiltered || selectedFromAll || tasks[0] || allTasks[0] || null;
  if (selectedTask && Number(selectedTask.id) !== Number(selectedTaskId)) {
    setSelectedTaskId(selectedTask.id);
  }
  renderTaskDetail(selectedTask);
  if (selectedTaskId && !selectedFromAll) {
    toast(`Task T${selectedTaskId} not found in current state`);
  }

  renderActivity(s.activityTail || []);
  document.getElementById('log').textContent = s.taskLogTail || '';

  // Render Models tab (fetches its own data from /api/models)
  renderModelsTab();
}

// ─── Models Tab ───────────────────────────────────────────────────────────────

// Agent roles and colors are loaded from registry via /api/models.
// These are empty fallback maps — populated dynamically from API data.
let ARCHETYPE_ROLES = {};
let ARCHETYPE_COLORS = {};

function _parseModelRef(ref) {
  if (!ref) return { provider: '?', model: '?' };
  const slash = ref.indexOf('/');
  if (slash < 0) return { provider: '?', model: ref };
  return { provider: ref.slice(0, slash), model: ref.slice(slash + 1) };
}

// Build per-provider health map from the rich modelsStatus JSON
// modelsStatus structure: { auth: { providers: [...], oauth: { providers: [...] } } }
function _buildProviderHealth(modelsStatus) {
  const health = {};
  if (!modelsStatus || typeof modelsStatus !== 'object') return health;

  // Check auth.providers[] for per-provider effective auth
  const authProviders = (modelsStatus.auth && Array.isArray(modelsStatus.auth.providers))
    ? modelsStatus.auth.providers : [];
  for (const p of authProviders) {
    const name = p.provider || '';
    if (!name) continue;
    const effective = p.effective || {};
    const profiles = p.profiles || {};
    health[name] = {
      authKind: effective.kind || 'unknown',
      authDetail: effective.detail || '',
      profileCount: profiles.count || 0,
      oauthCount: profiles.oauth || 0,
      status: 'configured',
    };
    // Check if it has usable auth
    if (effective.kind === 'profiles' || effective.kind === 'models.json' || effective.kind === 'env') {
      health[name].status = 'ok';
    }
  }

  // Check auth.oauth.providers[] for OAuth token health
  const oauthProviders = (modelsStatus.auth && modelsStatus.auth.oauth && Array.isArray(modelsStatus.auth.oauth.providers))
    ? modelsStatus.auth.oauth.providers : [];
  for (const op of oauthProviders) {
    const name = op.provider || '';
    if (!name) continue;
    if (!health[name]) health[name] = { status: 'unknown' };
    if (op.status === 'ok') {
      health[name].oauthStatus = 'ok';
      health[name].status = 'ok';
      if (op.remainingMs) {
        const hours = Math.round(op.remainingMs / 3600000);
        health[name].oauthExpiry = hours > 24 ? `${Math.round(hours/24)}d` : `${hours}h`;
      }
    } else if (op.status === 'missing') {
      health[name].oauthStatus = 'missing';
      // Don't override status if already ok from API key
    } else {
      health[name].oauthStatus = op.status || 'unknown';
    }
  }

  // claude-cli is always "ok" if the CLI binary is on PATH (no API key needed)
  if (!health['claude-cli']) health['claude-cli'] = {};
  health['claude-cli'].status = 'ok';
  health['claude-cli'].authKind = 'cli-binary';
  health['claude-cli'].authDetail = 'Local Claude CLI';

  // Overall error from modelsStatus
  if (modelsStatus.error) {
    health._error = modelsStatus.error;
  }

  return health;
}

function _providerHealthBadge(providerName, providerHealth) {
  const h = providerHealth[providerName];
  if (!h) return '<span style="color:#9ca3af">⚪ no data</span>';
  if (h.status === 'ok') {
    let extra = '';
    if (h.oauthExpiry) extra = ` <span class="muted">(OAuth: ${h.oauthExpiry} left)</span>`;
    else if (h.authKind === 'models.json') extra = ` <span class="muted">(API key)</span>`;
    else if (h.authKind === 'cli-binary') extra = ` <span class="muted">(local CLI)</span>`;
    return `<span style="color:#22c55e">🟢 ok</span>${extra}`;
  }
  if (h.status === 'configured') return '<span style="color:#f59e0b">🟡 configured</span>';
  return '<span style="color:#9ca3af">⚪ unknown</span>';
}

function _healthDot(provider, providerHealth, modelHealthMap, modelRef) {
  // If we have runtime model health data, prefer it over auth-only status
  if (modelHealthMap && modelRef) {
    const key = modelRef.provider + '/' + modelRef.model;
    const mh = modelHealthMap[key];
    if (mh) {
      if (mh.status === 'healthy') return '🟢';
      if (mh.status === 'degraded') return '🟡';
      if (mh.status === 'down') return '🔴';
    }
  }
  // Fall back to auth status
  const h = providerHealth[provider];
  if (!h) return '⚪';
  if (h.status === 'ok') return '🟢';
  if (h.status === 'configured') return '🟡';
  return '⚪';
}

async function renderModelsTab() {
  const container = document.getElementById('models-content');
  if (!container) return;

  try {
    const res = await fetch('/api/models', { cache: 'no-store' });
    if (!res.ok) {
      container.innerHTML = `<div class="card"><div class="k" style="color:#ef4444">Failed to load models data (${res.status})</div></div>`;
      return;
    }
    const data = await res.json();
    const archetypes = data.archetypes || [];
    const providers = data.providers || {};
    const modelsStatus = data.modelsStatus || {};
    const modelHealth = data.modelHealth || {};
    const modelHealthMap = (modelHealth.models || {});
    const modelSkipList = (data.modelSkipList || {}).skipped || {};
    const aliases = data.aliases || {};
    const thinkingDefault = data.thinkingDefault || 'medium';

    // Populate role/color maps from API data (single source of truth: registry.json)
    for (const arch of archetypes) {
      if (arch.role) ARCHETYPE_ROLES[arch.id] = arch.role;
      if (arch.color) ARCHETYPE_COLORS[arch.id] = arch.color;
    }

    // Build health map from modelsStatus
    const providerHealth = _buildProviderHealth(modelsStatus);

    let html = '';

    // ── Section 1: Archetype Cards ──
    html += `<h3 style="margin-bottom:12px">Agent Archetypes</h3>`;
    html += `<div class="row" style="margin-bottom:16px">`;

    for (const arch of archetypes) {
      const role = ARCHETYPE_ROLES[arch.id] || 'Agent';
      const col = ARCHETYPE_COLORS[arch.id] || '#6b7280';
      const isDefault = arch.default;

      html += `<div class="card" style="flex:1; min-width:260px; border-top:3px solid ${col};">`;
      html += `<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">`;
      html += `<span style="font-weight:600; font-size:15px; color:${col};">${arch.id}</span>`;
      if (isDefault) html += `<span style="background:#dbeafe; color:#1d4ed8; font-size:10px; padding:2px 6px; border-radius:4px; font-weight:500;">DEFAULT</span>`;
      html += `</div>`;
      html += `<div class="muted" style="margin-bottom:10px">${role}</div>`;
      html += `<div class="k" style="margin-bottom:4px">Thinking: <span style="font-weight:500">${thinkingDefault}</span></div>`;

      // Model ladder
      html += `<div class="k" style="margin-top:8px; margin-bottom:4px">Model Ladder</div>`;
      html += `<div style="font-size:12px;">`;
      const primary = arch.primary || '?';
      const pRef = _parseModelRef(primary);
      const pDot = _healthDot(pRef.provider, providerHealth, modelHealthMap, pRef);
      const pSkipped = modelSkipList[pRef.provider + '/' + pRef.model];
      html += `<div style="padding:3px 0;"><span style="font-weight:600;">①</span> ${pDot} <code style="background:#f3f4f6; padding:1px 4px; border-radius:3px;">${primary}</code> <span class="muted">(primary)</span>`;
      if (pSkipped) html += ` <span style="background:#fef2f2; color:#dc2626; font-size:10px; padding:1px 5px; border-radius:3px; font-weight:500;">SKIPPED</span>`;
      html += `</div>`;
      (arch.fallbacks || []).forEach((fb, i) => {
        const fRef = _parseModelRef(fb);
        const fDot = _healthDot(fRef.provider, providerHealth, modelHealthMap, fRef);
        const nums = ['②','③','④','⑤','⑥','⑦','⑧','⑨','⑩'];
        const num = nums[i] || '•';
        const fSkipped = modelSkipList[fRef.provider + '/' + fRef.model];
        html += `<div style="padding:3px 0;"><span style="font-weight:600;">${num}</span> ${fDot} <code style="background:#f3f4f6; padding:1px 4px; border-radius:3px;">${fb}</code>`;
        if (fSkipped) html += ` <span style="background:#fef2f2; color:#dc2626; font-size:10px; padding:1px 5px; border-radius:3px; font-weight:500;">SKIPPED</span>`;
        html += `</div>`;
      });
      html += `</div>`;

      // Subagents info (for hermes)
      if (arch.subagents) {
        html += `<div class="k" style="margin-top:10px; margin-bottom:4px">Can delegate to</div>`;
        html += `<div style="font-size:12px;">`;
        (arch.subagents.allowAgents || []).forEach(a => {
          const c = ARCHETYPE_COLORS[a] || '#6b7280';
          html += `<span style="background:${c}15; padding:2px 6px; border-radius:4px; border:1px solid ${c}30; color:${c}; font-size:11px; margin-right:4px;">${a}</span>`;
        });
        html += `</div>`;
      }

      html += `</div>`;
    }
    html += `</div>`;

    // ── Section 1.5: Model Health (runtime) ──
    const modelIds = Object.keys(modelHealthMap);
    if (modelIds.length > 0) {
      html += `<h3 style="margin-bottom:12px">Model Health <span class="muted" style="font-size:12px; font-weight:400;">(last ${modelHealth.windowMinutes || 60}min)</span></h3>`;
      html += `<div class="row" style="margin-bottom:16px">`;

      for (const mid of modelIds) {
        const mh = modelHealthMap[mid];
        const isSkipped = !!modelSkipList[mid];
        const borderColor = mh.status === 'healthy' ? '#22c55e' : mh.status === 'degraded' ? '#f59e0b' : mh.status === 'down' ? '#ef4444' : '#9ca3af';
        const statusEmoji = mh.status === 'healthy' ? '🟢' : mh.status === 'degraded' ? '🟡' : mh.status === 'down' ? '🔴' : '⚪';
        const pct = Math.round((mh.successRate || 0) * 100);
        const avgSec = mh.avgDurationMs ? (mh.avgDurationMs / 1000).toFixed(0) + 's' : '—';
        const p95Sec = mh.p95DurationMs ? (mh.p95DurationMs / 1000).toFixed(0) + 's' : '—';

        // Time ago for last success/failure
        const now = Date.now();
        let lastOk = '—';
        if (mh.lastSuccess) {
          const ago = Math.round((now - new Date(mh.lastSuccess).getTime()) / 60000);
          lastOk = ago < 1 ? '<1m ago' : ago + 'm ago';
        }
        let lastFail = '—';
        if (mh.lastFailure) {
          const ago = Math.round((now - new Date(mh.lastFailure).getTime()) / 60000);
          lastFail = ago < 1 ? '<1m ago' : ago + 'm ago';
        }

        html += `<div class="card" style="flex:1; min-width:240px; border-left:3px solid ${borderColor}; ${isSkipped ? 'opacity:0.6;' : ''}">`;
        html += `<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">`;
        html += `<span style="font-weight:600; font-size:14px;">${statusEmoji} ${mid}</span>`;
        if (isSkipped) html += `<span style="background:#fef2f2; color:#dc2626; font-size:10px; padding:2px 6px; border-radius:4px; font-weight:500;">SKIPPED</span>`;
        html += `</div>`;

        html += `<div style="font-size:13px; margin-bottom:4px;">${mh.totalRuns} runs · <span style="font-weight:500;">${pct}% success</span></div>`;
        html += `<div style="font-size:12px; color:#6b7280;">Avg: ${avgSec} · P95: ${p95Sec}</div>`;

        if (mh.lastSuccess) html += `<div style="font-size:12px; color:#6b7280;">Last OK: ${lastOk}</div>`;
        if (mh.lastFailure) html += `<div style="font-size:12px; color:#ef4444;">Last fail: ${lastFail}${mh.lastErrorReason ? ' (' + mh.lastErrorReason + ')' : ''}</div>`;

        // Skip toggle button
        const skipLabel = isSkipped ? 'Unskip' : 'Skip';
        const skipColor = isSkipped ? '#059669' : '#dc2626';
        html += `<div style="margin-top:8px;">`;
        html += `<button onclick="_toggleModelSkip('${mid}', ${!isSkipped})" style="font-size:11px; padding:3px 10px; border:1px solid ${skipColor}; color:${skipColor}; background:transparent; border-radius:4px; cursor:pointer;">${skipLabel}</button>`;
        html += `</div>`;

        html += `</div>`;
      }

      if (modelHealth.totalFallbacks > 0) {
        html += `<div class="card" style="flex:0 0 auto; min-width:180px; border-left:3px solid #f59e0b;">`;
        html += `<div style="font-weight:600; font-size:14px; margin-bottom:8px;">⚡ Fallbacks</div>`;
        html += `<div style="font-size:24px; font-weight:700; color:#f59e0b;">${modelHealth.totalFallbacks}</div>`;
        html += `<div style="font-size:12px; color:#6b7280;">in window</div>`;
        html += `</div>`;
      }

      html += `</div>`;
    }

    // ── Section 2: Provider Health ──
    html += `<h3 style="margin-bottom:12px">Provider Health</h3>`;
    if (providerHealth._error) {
      html += `<div class="card" style="margin-bottom:8px; border-left:3px solid #ef4444;"><div class="muted" style="color:#ef4444">⚠ modelsStatus error: ${providerHealth._error}</div></div>`;
    }
    html += `<div class="card" style="margin-bottom:16px">`;
    html += `<table style="width:100%; border-collapse:collapse; font-size:13px;">`;
    html += `<thead><tr style="text-align:left; border-bottom:2px solid #e5e7eb;">`;
    html += `<th style="padding:6px 8px;">Provider</th>`;
    html += `<th style="padding:6px 8px;">Auth Status</th>`;
    html += `<th style="padding:6px 8px;">Auth Method</th>`;
    html += `<th style="padding:6px 8px;">Models</th>`;
    html += `</tr></thead><tbody>`;

    for (const [name, info] of Object.entries(providers)) {
      const models = (info.models || []).join(', ');
      const badge = _providerHealthBadge(name, providerHealth);
      const h = providerHealth[name] || {};
      const authMethod = h.authKind || '?';
      html += `<tr style="border-bottom:1px solid #f3f4f6;">`;
      html += `<td style="padding:6px 8px; font-weight:500;">${name}</td>`;
      html += `<td style="padding:6px 8px;">${badge}</td>`;
      html += `<td style="padding:6px 8px; font-size:12px; color:#6b7280;">${authMethod}</td>`;
      html += `<td style="padding:6px 8px; font-size:12px;"><code>${models}</code></td>`;
      html += `</tr>`;
    }
    html += `</tbody></table></div>`;

    // ── Section 3: Model Aliases ──
    if (Object.keys(aliases).length > 0) {
      html += `<h3 style="margin-bottom:12px">Model Aliases</h3>`;
      html += `<div class="card" style="margin-bottom:16px">`;
      html += `<table style="width:100%; border-collapse:collapse; font-size:13px;">`;
      html += `<thead><tr style="text-align:left; border-bottom:2px solid #e5e7eb;">`;
      html += `<th style="padding:6px 8px;">Alias</th>`;
      html += `<th style="padding:6px 8px;">Resolves To</th>`;
      html += `</tr></thead><tbody>`;
      for (const [alias, config] of Object.entries(aliases)) {
        html += `<tr style="border-bottom:1px solid #f3f4f6;">`;
        html += `<td style="padding:6px 8px; font-weight:500;"><code>${alias}</code></td>`;
        html += `<td style="padding:6px 8px;"><code>${config.alias || JSON.stringify(config)}</code></td>`;
        html += `</tr>`;
      }
      html += `</tbody></table></div>`;
    }

    // ── Section 4: Resolved Default ──
    const resolvedDefault = modelsStatus.resolvedDefault || modelsStatus.defaultModel || '';
    if (resolvedDefault) {
      html += `<div class="card" style="margin-bottom:16px">`;
      html += `<div class="k">Resolved Default Model</div>`;
      html += `<div style="margin-top:4px; font-size:14px; font-weight:500;"><code>${resolvedDefault}</code></div>`;
      const fallbacks = modelsStatus.fallbacks || [];
      if (fallbacks.length) html += `<div class="muted" style="margin-top:4px">Fallbacks: ${fallbacks.join(' → ')}</div>`;
      html += `</div>`;
    }

    // ── Section 5: Raw modelsStatus ──
    html += `<details style="margin-top:12px"><summary class="muted" style="cursor:pointer">Raw modelsStatus JSON</summary>`;
    html += `<pre style="margin-top:8px; font-size:11px; max-height:300px; overflow:auto; background:#f9fafb; padding:8px; border-radius:4px; border:1px solid #e5e7eb;">${JSON.stringify(modelsStatus, null, 2)}</pre>`;
    html += `</details>`;

    container.innerHTML = html;
  } catch (err) {
    container.innerHTML = `<div class="card"><div class="k" style="color:#ef4444">Error loading models: ${err.message}</div></div>`;
  }
}

async function _toggleModelSkip(modelId, skip) {
  const reason = skip ? prompt('Reason for skipping ' + modelId + ':', 'API degraded') : '';
  if (skip && reason === null) return; // user cancelled
  try {
    const r = await fetch('/api/models/skip', {
      method: 'POST',
      headers: headersWithAuth(),
      body: JSON.stringify({ model: modelId, skip: skip, reason: reason || 'manual' }),
    });
    const j = await r.json().catch(() => ({ error: 'bad response' }));
    if (!r.ok) { alert('Error: ' + (j.error || r.status)); return; }
    renderModelsTab(); // refresh
  } catch (e) {
    alert('Error: ' + e.message);
  }
}

readActivityFiltersFromUrl();
readTaskFiltersFromUrl();
setTab(getTabFromUrl());

let globalSearchCtl = null;
let globalSearchTimer = null;


let memorySearchCtl = null;
let memorySearchTimer = null;

function renderMemorySnippetWithHighlights(snippet, highlights) {
  const raw = (snippet == null ? '' : String(snippet));
  const marks = Array.isArray(highlights) ? highlights : [];
  if (!marks.length) return escapeHtml(raw);

  const ranges = [];
  for (const m of marks) {
    if (!Array.isArray(m) || m.length < 2) continue;
    const sRaw = Number(m[0]);
    const eRaw = Number(m[1]);
    if (!Number.isFinite(sRaw) || !Number.isFinite(eRaw)) continue;
    const s = Math.max(0, Math.floor(sRaw));
    const e = Math.min(raw.length, Math.max(s, Math.floor(eRaw)));
    if (e > s) ranges.push([s, e]);
  }
  if (!ranges.length) return escapeHtml(raw);

  ranges.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const merged = [];
  for (const [s, e] of ranges) {
    const last = merged[merged.length - 1];
    if (!last || s > last[1]) {
      merged.push([s, e]);
    } else if (e > last[1]) {
      last[1] = e;
    }
  }

  let out = '';
  let pos = 0;
  for (const [s, e] of merged) {
    if (e <= pos) continue;
    if (s > pos) out += escapeHtml(raw.slice(pos, s));
    out += `<mark>${escapeHtml(raw.slice(s, e))}</mark>`;
    pos = e;
  }
  out += escapeHtml(raw.slice(pos));
  return out;
}

function memoryCategoryLabel(path, cat) {
  if (cat === 'daily' || cat === 'core' || cat === 'specialized') return cat;
  const p = String(path || '').trim();
  const base = p.split('/').pop() || '';
  if (/^\d{4}-\d{2}-\d{2}\.md$/i.test(base)) return 'daily';
  if (/^(MEMORY|TASK_SNAPSHOT)\.md$/i.test(base)) return 'core';
  return 'specialized';
}

async function runMemorySearch(q) {
  const out = document.getElementById('memory_results');
  const meta = document.getElementById('memory_search_meta');
  if (!out) return;

  const qq = (q || '').trim();
  if (!qq) {
    out.innerHTML = '<div class="muted">Type to search memories…</div>';
    if (meta) meta.textContent = '';
    return;
  }

  try { if (memorySearchCtl) memorySearchCtl.abort(); } catch (e) {}
  memorySearchCtl = new AbortController();
  const startMs = performance.now();

  out.innerHTML = '<div class="muted">Searching memory…</div>';
  if (meta) meta.textContent = '';

  try {
    const res = await fetch(`/api/memory/search?q=${encodeURIComponent(qq)}&limit=60`, { signal: memorySearchCtl.signal, cache: 'no-store' });
    const data = await res.json();
    const items = (data.results || []).slice(0, 60);
    const elapsed = Math.max(0, Math.round(performance.now() - startMs));

    if (meta) meta.textContent = `${items.length} results in ${elapsed}ms`;

    if (!items.length) {
      out.innerHTML = `<div class="muted">No matches for '${escapeHtml(qq)}' -- try broader terms</div>`;
      return;
    }

    const cards = [];
    for (const r of items) {
      const path = String(r.path || r.ref || '').trim();
      const line = Number(r.line);
      const score = Math.max(0, Math.min(1, Number(r.score) || 0));
      const scorePct = Math.round(score * 1000) / 10;
      const headPath = path || '[memory]';
      const cat = memoryCategoryLabel(path, String(r.category || '').trim());
      const snippet = String(r.snippet || '').trim();
      const highlighted = renderMemorySnippetWithHighlights(snippet, r.highlights);
      cards.push(
        `<div class="memory-result-card">`
        + `<div class="memory-result-head">`
        + `<a class="memory-result-path" href="#" onclick='openMemFile(${JSON.stringify(path).replace(/'/g, "&#39;")}); return false;'>${escapeHtml(headPath)}</a>`
        + `<span class="badge">${Number.isFinite(line) && line > 0 ? `L${line}` : 'L?'}</span>`
        + `</div>`
        + `<div class="memory-result-meta">`
        + `<span class="memory-category ${cat}">${cat}</span>`
        + `<div class="memory-result-score"><div class="memory-result-score-fill" style="width:${scorePct}%"></div></div>`
        + `<span class="memory-score-label">${Math.round(scorePct)}%</span>`
        + `</div>`
        + `<div class="memory-snippet">${highlighted || '<span class="muted">(no snippet)</span>'}</div>`
        + `</div>`
      );
    }
    out.innerHTML = cards.join('');
  } catch (e) {
    if ((e && e.name) === 'AbortError') return;
    out.innerHTML = `<div class="muted">Error: ${escapeHtml(e.message || e)}</div>`;
  }
}

// ── Phase 1: Memory status dashboard ──
let _memStatusLoading = false;
async function loadMemoryStatus() {
  if (_memStatusLoading) return;
  _memStatusLoading = true;
  try {
    const res = await fetch('/api/memory/status', { cache: 'no-store' });
    const d = await res.json();

    // Corpus card
    const corpusEl = document.getElementById('mem_corpus');
    if (corpusEl) {
      const kb = (d.totalBytes / 1024).toFixed(1);
      const age = d.newestMtimeMs ? fmtAgeSec((Date.now() - d.newestMtimeMs) / 1000) : 'n/a';
      corpusEl.innerHTML =
        `<div style="font-size:22px; font-weight:700">${d.totalMarkdownFiles || 0}</div>` +
        `<div class="muted">markdown files &middot; ${d.totalLines || 0} lines &middot; ${kb} KB</div>` +
        `<div class="muted" style="margin-top:4px">Last update: ${age} ago</div>`;
    }

    // Source breakdown card
    const srcEl = document.getElementById('mem_sources');
    if (srcEl) {
      const c = d.categories || {};
      const items = [
        { label: 'Daily notes', count: c.daily_notes || 0, color: '#3b82f6' },
        { label: 'Long-term', count: c.long_term || 0, color: '#10b981' },
        { label: 'Specialized', count: c.specialized || 0, color: '#f59e0b' },
        { label: 'State (JSON)', count: c.state || 0, color: '#6b7280' },
      ];
      const total = items.reduce((s, x) => s + x.count, 0) || 1;
      let html = '<div style="margin-bottom:6px">';
      // stacked bar
      html += '<div style="display:flex; height:10px; border-radius:4px; overflow:hidden; margin-bottom:8px">';
      for (const it of items) {
        const pct = ((it.count / total) * 100).toFixed(1);
        if (it.count > 0) html += `<div style="width:${pct}%; background:${it.color}" title="${it.label}: ${it.count}"></div>`;
      }
      html += '</div>';
      for (const it of items) {
        html += `<div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${it.color};margin-right:6px"></span>${it.label}: <b>${it.count}</b></div>`;
      }
      html += '</div>';
      srcEl.innerHTML = html;
    }

    // Health card
    const healthEl = document.getElementById('mem_health');
    if (healthEl) {
      const icons = { ok: '&#9679;', stale: '&#9679;', missing: '&#9679;', error: '&#9679;', absent: '&#9679;' };
      const colors = { ok: '#10b981', stale: '#f59e0b', missing: '#ef4444', error: '#ef4444', absent: '#6b7280' };
      let html = '';
      for (const h of (d.health || [])) {
        const c = colors[h.status] || '#6b7280';
        const icon = icons[h.status] || '?';
        const ageStr = h.ageHours != null ? ` (${h.ageHours < 1 ? '<1h' : Math.round(h.ageHours) + 'h'} ago)` : '';
        html += `<div style="margin-bottom:4px"><span style="color:${c}">${icon}</span> <b>${h.name}</b>: ${h.status}${ageStr}</div>`;
      }
      healthEl.innerHTML = html || '<div class="muted">No checks</div>';
    }

    // File inventory
    const filesEl = document.getElementById('mem_files');
    if (filesEl) {
      const lines = [];
      for (const f of (d.files || []).slice(0, 40)) {
        const age = f.mtimeMs ? fmtAgeSec((Date.now() - f.mtimeMs) / 1000) : '?';
        const sz = f.bytes < 1024 ? `${f.bytes}B` : `${(f.bytes / 1024).toFixed(1)}K`;
        const lc = f.lines > 0 ? `${f.lines}L` : '';
        const tag = f.category === 'daily_notes' ? ' [daily]' : f.category === 'long_term' ? ' [core]' : f.category === 'state' ? ' [state]' : '';
        const meta = `${age.padStart(5)}  ${sz.padStart(7)}  ${lc.padStart(5)}  `;
        const esc = f.path.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
        lines.push(meta + `<a href="#" onclick="openMemFile('${esc}');return false" style="color:#2563eb;text-decoration:none" onmouseover="this.style.textDecoration='underline'" onmouseout="this.style.textDecoration='none'">${esc}</a>${tag}`);
      }
      filesEl.innerHTML = lines.join('\n') || 'No files found';
    }
  } catch (e) {
    const corpusEl = document.getElementById('mem_corpus');
    if (corpusEl) corpusEl.textContent = `Error: ${e.message || e}`;
  } finally {
    _memStatusLoading = false;
  }
}

async function reindexMemory() {
  try {
    await post('/api/memory/reindex', {});
    toast('Memory reindexed');
    loadMemoryStatus();
  } catch (e) {
    toast('Reindex error: ' + (e.message || e));
  }
}

async function openMemFile(path) {
  const viewer = document.getElementById('mem_viewer');
  const title = document.getElementById('mem_viewer_title');
  const content = document.getElementById('mem_viewer_content');
  if (!viewer || !content) return;

  viewer.style.display = 'block';
  title.textContent = path;
  content.textContent = 'Loading...';

  try {
    const res = await fetch(`/api/memory/file?path=${encodeURIComponent(path)}`, { cache: 'no-store' });
    const d = await res.json();
    if (d.error) {
      content.textContent = `Error: ${d.error}`;
      return;
    }
    content.textContent = d.content || '(empty file)';
    title.textContent = `${d.name} \u2014 ${d.lines} lines, ${d.bytes < 1024 ? d.bytes + 'B' : (d.bytes/1024).toFixed(1) + 'K'}`;
  } catch (e) {
    content.textContent = `Fetch error: ${e.message || e}`;
  }
}

function closeMemViewer() {
  const viewer = document.getElementById('mem_viewer');
  if (viewer) viewer.style.display = 'none';
}

function initMemorySearch() {
  const q = document.getElementById('memory_q');
  if (!q) return;
  q.addEventListener('input', () => {
    if (memorySearchTimer) clearTimeout(memorySearchTimer);
    memorySearchTimer = setTimeout(() => runMemorySearch(q.value), 180);
  });
}

async function runGlobalSearch(q) {
  const out = document.getElementById('global_results');
  if (!out) return;
  const qq = (q || '').trim();
  if (!qq) { out.textContent = 'Type to search…'; return; }

  // cancel previous
  try { if (globalSearchCtl) globalSearchCtl.abort(); } catch (e) {}
  globalSearchCtl = new AbortController();

  out.textContent = 'Searching…';
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(qq)}`, { signal: globalSearchCtl.signal, cache: 'no-store' });
    const data = await res.json();
    const rows = [];
    for (const r of (data.results || []).slice(0, 40)) {
      rows.push(`[${r.kind}] ${r.ref || ''} ${r.title || ''}`.trim());
      if (r.snippet) rows.push((r.snippet || '').trim());
      rows.push('');
    }
    out.textContent = rows.join('\n').trim() || 'NO_MATCHES';
  } catch (e) {
    if ((e && e.name) === 'AbortError') return;
    out.textContent = `Error: ${e.message || e}`;
  }
}

function initGlobalSearch() {
  const q = document.getElementById('global_q');
  if (!q) return;
  q.addEventListener('input', () => {
    if (globalSearchTimer) clearTimeout(globalSearchTimer);
    globalSearchTimer = setTimeout(() => runGlobalSearch(q.value), 180);
  });
}

document.addEventListener('keydown', (e) => {
  const k = (e.key || '').toLowerCase();
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && k === 'k') {
    e.preventDefault();
    const gq = document.getElementById('global_q');
    if (gq) gq.focus();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && k === 'k') {
    e.preventDefault();
    const tq = document.getElementById('task_q');
    if (tq) tq.focus();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && k === 'm') {
    e.preventDefault();
    const mq = document.getElementById('memory_q');
    if (mq) mq.focus();
  }
});

// ─── Incidents Tab ─────────────────────────────────────────────────────────────

const INCIDENT_CATEGORIES = [
  "agent-crash", "agent-timeout", "agent-error", "tool-failure",
  "task-blocked", "retry-exhausted", "rate-limit", "context-overflow",
  "deploy-failure", "health-check-fail", "connectivity", "pairing-failure",
  "data-inconsistency", "performance", "security", "config-error",
  "resource-exhaustion", "delivery-failure", "unexpected-behavior",
];

function initIncidentFilters() {
  const catSel = document.getElementById('inc_category');
  if (!catSel) return;
  for (const c of INCIDENT_CATEGORIES) {
    const opt = document.createElement('option');
    opt.value = c;
    opt.textContent = c;
    catSel.appendChild(opt);
  }
}

function sevBadgeClass(sev) {
  return 'badge sev-' + (sev || 'info');
}

let _incDetailCounter = 0;

async function loadIncidents() {
  const sev = document.getElementById('inc_severity')?.value || '';
  const cat = document.getElementById('inc_category')?.value || '';
  const resolved = document.getElementById('inc_resolved')?.value || '';
  const params = new URLSearchParams();
  if (sev) params.set('severity', sev);
  if (cat) params.set('category', cat);
  if (resolved) params.set('resolved', resolved);
  params.set('limit', '100');

  try {
    const res = await fetch(`/api/incidents?${params}`, { cache: 'no-store' });
    const data = await res.json();
    const tbody = document.getElementById('incidentTableBody');
    if (!tbody) return;
    tbody.innerHTML = '';

    for (const inc of (data.incidents || [])) {
      const tr = document.createElement('tr');
      const ts = (inc.ts || '').replace('T', ' ').slice(0, 19) + 'Z';
      const detailId = `inc-detail-${_incDetailCounter++}`;
      const hasDetail = !!(inc.detail || inc.context);
      const detailContent = [
        inc.detail || '',
        inc.context ? '\n\nContext: ' + JSON.stringify(inc.context, null, 2) : '',
        inc.chain_id ? '\nChain: ' + inc.chain_id : '',
        inc.parent_id ? '\nParent: ' + inc.parent_id : '',
        (inc.tags && inc.tags.length) ? '\nTags: ' + inc.tags.join(', ') : '',
      ].join('');
      tr.innerHTML = `
        <td style="font-size:12px; white-space:nowrap">${ts}<br><span class="muted">${inc.id || ''}</span></td>
        <td><span class="${sevBadgeClass(inc.severity)}">${inc.severity}</span></td>
        <td style="font-size:12px">${inc.category || ''}</td>
        <td style="font-size:12px">${inc.source || ''}<br><span class="muted">${inc.detection || ''}</span></td>
        <td style="font-size:13px">${inc.summary || ''}
          ${hasDetail ? `<div id="${detailId}" class="inc-detail-box">${detailContent.replace(/</g, '&lt;')}</div>` : ''}
        </td>
        <td>${hasDetail ? `<span class="inc-detail-toggle" onclick="document.getElementById('${detailId}').style.display=document.getElementById('${detailId}').style.display==='block'?'none':'block'">show</span>` : ''}</td>
      `;
      tbody.appendChild(tr);
    }

    if (!data.incidents?.length) {
      const tr = document.createElement('tr');
      tr.innerHTML = '<td colspan="6" class="muted" style="text-align:center; padding:20px">No incidents found</td>';
      tbody.appendChild(tr);
    }
  } catch (e) {
    toast(`Incidents error: ${e.message}`);
  }

  // Also load stats
  try {
    const statsRes = await fetch('/api/incidents/stats', { cache: 'no-store' });
    const stats = await statsRes.json();
    const el = document.getElementById('incStatsContent');
    if (el && stats.ok) {
      const sev = stats.by_severity || {};
      const lines = [];
      if (sev.critical) lines.push(`<span class="${sevBadgeClass('critical')}">${sev.critical} critical</span>`);
      if (sev.error) lines.push(`<span class="${sevBadgeClass('error')}">${sev.error} error</span>`);
      if (sev.warning) lines.push(`<span class="${sevBadgeClass('warning')}">${sev.warning} warning</span>`);
      if (sev.info) lines.push(`<span class="${sevBadgeClass('info')}">${sev.info} info</span>`);
      el.innerHTML = lines.length
        ? `<div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:4px">${lines.join('')}</div><div class="muted" style="margin-top:6px">Total: ${stats.total} in last ${stats.hours}h</div>`
        : '<span class="muted">No incidents in last 24h</span>';
    }
  } catch {}
}

// ── Communications tab ──

function fmtBytes(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024) return bytes + ' B';
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
}

function fmtRelativeTime(ms) {
  if (!ms) return 'never';
  const ago = Date.now() - ms;
  if (ago < 0) return 'just now';
  const sec = ago / 1000;
  if (sec < 60) return Math.round(sec) + 's ago';
  const min = sec / 60;
  if (min < 60) return Math.round(min) + 'm ago';
  const hr = min / 60;
  if (hr < 48) return Math.round(hr) + 'h ago';
  return Math.round(hr / 24) + 'd ago';
}

async function renderCommsTab() {
  const el = document.getElementById('comms-content');
  if (!el) return;

  try {
    const res = await fetch('/api/comms', { cache: 'no-store' });
    const data = await res.json();
    if (!data.ok) { el.innerHTML = '<pre>Error: ' + (data.error || 'unknown') + '</pre>'; return; }

    let html = '';

    // DM cards
    html += '<h4 style="margin:16px 0 8px">Direct Messages</h4>';
    if (data.dms.length === 0) {
      html += '<div class="muted">No contacts found.</div>';
    } else {
      html += '<div class="row" style="flex-wrap:wrap; gap:12px;">';
      for (const dm of data.dms) {
        const uid = dm.userId || '?';
        const name = dm.contactName || dm.firstName || dm.username || ('User ' + uid);
        const subtitle = dm.contactRole || dm.contactRelation || '';
        const handle = dm.username ? '@' + dm.username : '';
        const botLabel = dm.botLabel || '';
        const agentId = dm.agentId || '';
        const hasSession = !!dm.sessionFile;
        const fileExists = !!dm.sessionFileExists;
        const hasPairing = !!dm.pendingPairing && !dm.onAllowlist;

        let statusDot, statusLabel;
        if (fileExists && dm.messageCount > 0) {
          statusDot = '#4caf50'; statusLabel = 'active';
        } else if (hasPairing) {
          statusDot = '#ff9800'; statusLabel = 'pairing pending';
        } else if (hasSession && !fileExists) {
          statusDot = '#f44336'; statusLabel = 'session file missing';
        } else if (hasSession) {
          statusDot = '#666'; statusLabel = 'session exists, no messages';
        } else {
          statusDot = '#555'; statusLabel = 'never chatted';
        }

        const botBadge = botLabel
          ? `<span class="badge ${dm.accountId === 'ceo' ? 'stuck' : 'done'}" style="font-size:11px;">${botLabel}</span>`
          : '';
        const agentBadge = agentId
          ? `<span class="muted" style="font-size:11px; border:1px solid #555; border-radius:4px; padding:1px 5px;">${agentId}</span>`
          : '';

        html += `<div class="card" style="min-width:240px; max-width:340px; flex:1;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <div>
              <strong>${name}</strong>${subtitle ? '<span class="muted" style="font-size:12px; margin-left:4px;">' + subtitle + '</span>' : ''}
            </div>
            <span style="display:inline-block; width:10px; height:10px; border-radius:50%; background:${statusDot};" title="${statusLabel}"></span>
          </div>
          <div style="display:flex; gap:6px; align-items:center; margin-top:4px; flex-wrap:wrap;">
            ${botBadge}${agentBadge}
            ${handle ? '<span class="muted" style="font-size:12px;">' + handle + '</span>' : ''}
            <span class="muted" style="font-size:12px;">ID: ${uid}</span>
            <span class="badge ${dm.onAllowlist ? 'done' : 'blocked'}" style="font-size:10px;">${dm.onAllowlist ? 'allowlist' : 'not on allowlist'}</span>
          </div>
          <div style="margin-top:8px; font-size:13px;">
            ${fileExists ? `<div>Messages: <strong>${dm.messageCount}</strong> · Size: ${fmtBytes(dm.fileSize)}</div>` : ''}
            ${dm.updatedAt ? `<div>Last active: <strong>${fmtRelativeTime(dm.updatedAt)}</strong></div>` : '<div class="muted">Never chatted</div>'}
            ${hasSession && !fileExists ? '<div style="color:#f44336;">Session file missing</div>' : ''}
            ${hasPairing ? '<div>Pairing: <span class="badge stuck">PENDING</span> code=' + dm.pendingPairing.code + '</div>' : ''}
          </div>
          ${dm.sessionFile ? '<div class="muted" style="font-size:11px; margin-top:6px; word-break:break-all;">ctx: ' + dm.sessionFile + '</div>' : ''}
        </div>`;
      }
      html += '</div>';
    }

    // Group cards
    html += '<h4 style="margin:24px 0 8px">Groups</h4>';
    if (data.groups.length === 0) {
      html += '<div class="muted">No group sessions found.</div>';
    } else {
      html += '<div class="row" style="flex-wrap:wrap; gap:12px;">';
      for (const g of data.groups) {
        const gName = g.displayName || g.groupId;
        const gType = g.groupType ? ` (${g.groupType})` : '';
        html += `<div class="card" style="min-width:240px; max-width:340px; flex:1;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <strong>${gName}</strong>
            <span style="display:inline-block; width:10px; height:10px; border-radius:50%; background:${g.messageCount > 0 ? '#4caf50' : '#666'};" title="${g.messageCount > 0 ? 'active' : 'idle'}"></span>
          </div>
          <div style="display:flex; gap:6px; align-items:center; margin-top:4px;">
            <span class="badge done" style="font-size:11px;">${g.botLabel || g.agentId || ''}</span>
            <span class="muted" style="font-size:12px;">ID: ${g.groupId || '?'}${gType}</span>
          </div>
          <div style="margin-top:8px; font-size:13px;">
            <div>Messages: <strong>${g.messageCount}</strong> · Size: ${fmtBytes(g.fileSize)}</div>
            <div>Last active: <strong>${fmtRelativeTime(g.updatedAt)}</strong></div>
          </div>
          <div class="muted" style="font-size:11px; margin-top:6px; word-break:break-all;">ctx: ${g.sessionFile || 'none'}</div>
        </div>`;
      }
      html += '</div>';
    }

    // Footer
    html += `<div class="muted" style="margin-top:24px; padding:12px; border-top:1px solid #333; font-size:12px;">
      Directory: <code>${data.directoryPath || 'unknown'}</code><br>
      Isolation: <strong>per-channel-peer</strong> — each DM and group gets its own session file (no cross-chat contamination)
    </div>`;

    el.innerHTML = html;
  } catch (e) {
    el.innerHTML = '<pre>Failed to load comms: ' + e.message + '</pre>';
  }
}

renderCommsTab();
setInterval(renderCommsTab, 30000);

initIncidentFilters();
loadIncidents();
setInterval(loadIncidents, 60000);

initGlobalSearch();
initMemorySearch();
loadMemoryStatus();
load();
setInterval(load, 30000);
setInterval(loadMemoryStatus, 60000);

#!/usr/bin/env python3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import json
import os

from townhall_proposal_schema import (
    create_from_payload,
    normalize_row,
    transition_market_mode,
    transition_settlement_status,
    transition_status,
)
from townhall_bond_schema import create_from_payload as create_bond_from_payload, normalize_row as normalize_bond_row
from townhall_adapter import build_adapter

HOST = "0.0.0.0"
PORT = 3001
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "townhall-mvp"
ADAPTER_MODE = os.getenv("TOWNHALL_ADAPTER", "mock")
ADAPTER = build_adapter(ADAPTER_MODE, DATA_DIR)
ACTIVITY_FILE = DATA_DIR / "activity.jsonl"
UPGRADE_ALLOWED_ROLES = {
    role.strip().lower()
    for role in os.getenv("TOWNHALL_UPGRADE_ALLOWED_ROLES", "admin,owner,steward").split(",")
    if role.strip()
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_store() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # Keep adapter-owned stores initialized; activity remains local append-only jsonl.
    ADAPTER.load_proposals()
    ADAPTER.load_bonds()
    if not ACTIVITY_FILE.exists():
        ACTIVITY_FILE.write_text("", encoding="utf-8")


def append_activity_event(source: str, action: str, payload: dict) -> dict:
    ensure_store()
    event = {
        "ts": now_iso(),
        "source": str(source or "system"),
        "action": str(action or "unknown"),
        "payload": payload if isinstance(payload, dict) else {"value": payload},
    }
    with ACTIVITY_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def load_activity(limit: int = 200) -> list[dict]:
    ensure_store()
    try:
        lines = ACTIVITY_FILE.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    rows: list[dict] = []
    for raw in reversed(lines):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except Exception:
            continue
        if isinstance(row, dict):
            rows.append(row)
        if len(rows) >= max(1, min(limit, 1000)):
            break
    return rows


def load_proposals() -> list[dict]:
    ensure_store()
    rows: list[dict] = []
    for idx, row in enumerate(ADAPTER.load_proposals(), start=1):
        if isinstance(row, dict):
            rows.append(normalize_row(row, default_id=idx))
    return rows


def save_proposals(rows: list[dict]) -> None:
    ensure_store()
    ADAPTER.save_proposals(rows)


def load_bonds() -> list[dict]:
    ensure_store()
    rows: list[dict] = []
    for idx, row in enumerate(ADAPTER.load_bonds(), start=1):
        if isinstance(row, dict):
            rows.append(normalize_bond_row(row, default_id=idx))
    return rows


def save_bonds(rows: list[dict]) -> None:
    ensure_store()
    ADAPTER.save_bonds(rows)


def _to_decimal(value: object) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _fmt_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    text = format(normalized, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def compute_bond_summary(proposals: list[dict], bonds: list[dict]) -> dict[str, dict]:
    summary: dict[str, dict] = {}
    for proposal in proposals:
        pid = int(proposal.get("id", 0))
        summary[str(pid)] = {
            "proposalId": pid,
            "forTotal": "0",
            "againstTotal": "0",
            "netSignal": "0",
            "participants": [],
        }

    participant_maps: dict[str, dict[str, dict[str, Decimal | int]]] = {k: {} for k in summary.keys()}

    for bond in bonds:
        pid = int(bond.get("proposalId", 0))
        key = str(pid)
        if key not in summary:
            continue
        amount = _to_decimal(bond.get("amount"))
        side = str(bond.get("side") or "for").lower()
        actor = str(bond.get("actor") or "unknown")

        if side == "against":
            against = _to_decimal(summary[key]["againstTotal"]) + amount
            summary[key]["againstTotal"] = _fmt_decimal(against)
        else:
            fort = _to_decimal(summary[key]["forTotal"]) + amount
            summary[key]["forTotal"] = _fmt_decimal(fort)

        pmap = participant_maps[key]
        if actor not in pmap:
            pmap[actor] = {"actor": actor, "forTotal": Decimal("0"), "againstTotal": Decimal("0"), "bondCount": 0}
        row = pmap[actor]
        row["bondCount"] = int(row["bondCount"]) + 1
        if side == "against":
            row["againstTotal"] = _to_decimal(row["againstTotal"]) + amount
        else:
            row["forTotal"] = _to_decimal(row["forTotal"]) + amount

    for key, block in summary.items():
        net = _to_decimal(block["forTotal"]) - _to_decimal(block["againstTotal"])
        block["netSignal"] = _fmt_decimal(net)

        rows = []
        for prow in participant_maps[key].values():
            pfor = _to_decimal(prow["forTotal"])
            pagainst = _to_decimal(prow["againstTotal"])
            rows.append(
                {
                    "actor": str(prow["actor"]),
                    "forTotal": _fmt_decimal(pfor),
                    "againstTotal": _fmt_decimal(pagainst),
                    "netSignal": _fmt_decimal(pfor - pagainst),
                    "bondCount": int(prow["bondCount"]),
                }
            )

        rows.sort(key=lambda r: (_to_decimal(r["forTotal"]) + _to_decimal(r["againstTotal"]), r["actor"]), reverse=True)
        block["participants"] = rows

    return summary


HTML = """<!doctype html>
<html>
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Townhall MVP</title>
  <style>
    :root { color-scheme: dark; }
    body { font-family: Inter, system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; background:#0b0f14; color:#e7edf3; }
    .wrap { max-width: 1080px; margin: 32px auto; padding: 0 20px; }
    .surface { background:#131a22; border:1px solid #263241; border-radius:14px; }
    .card { padding:20px; margin-bottom:16px; }
    .panel { display:flex; flex-direction:column; gap:10px; }
    .heading { display:flex; align-items:center; justify-content:space-between; gap:10px; }
    h1,h2 { margin:0 0 8px; }
    h1 { font-size:28px; }
    h2 { font-size:18px; }
    .muted { color:#9cb0c5; }
    .tabs { display:flex; gap:10px; margin:16px 0 8px; flex-wrap:wrap; }
    .pill { border:1px solid #2a394a; border-radius:999px; padding:8px 14px; color:#c8d7e6; text-decoration:none; display:inline-block; background:transparent; }
    .pill.active { border-color:#1f6feb; color:#8fc0ff; }
    .table { width:100%; border-collapse: collapse; margin-top:12px; }
    .table th,.table td { border-bottom:1px solid #253140; padding:10px 8px; text-align:left; }
    .ok { color:#67d98f; font-weight:600; }
    code { background:#0e141b; padding:2px 6px; border-radius:6px; }
    input,textarea,button,select { width:100%; box-sizing:border-box; background:#0f151d; color:#e7edf3; border:1px solid #2b3a4a; border-radius:10px; padding:10px; }
    textarea { min-height:88px; }
    .btn { cursor:pointer; width:auto; padding:10px 14px; }
    .btn.primary { background:#1f6feb; border-color:#1f6feb; color:#f4f8ff; }
    .btn.ghost { background:transparent; border-color:#2a394a; color:#c8d7e6; }
    .grid { display:grid; grid-template-columns: 1fr 1fr; gap:12px; }
    .row { display:flex; gap:10px; align-items:center; }
    .badge { border:1px solid #2a394a; border-radius:999px; padding:3px 8px; font-size:12px; }
    .status { border:1px solid #314256; border-radius:999px; padding:2px 8px; font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
    .status.draft { border-color:#5b6b7b; color:#c6d4e2; }
    .status.active { border-color:#1f6feb; color:#8fc0ff; }
    .status.closed { border-color:#2f855a; color:#8ee3b0; }
    .status.unsettled { border-color:#f59e0b; color:#fcd34d; }
    .status.settled { border-color:#10b981; color:#86efac; }
    tr[data-id] { cursor:pointer; }
    tr[data-id].active { background:#101a26; }
    .detail { display:grid; grid-template-columns: 140px 1fr; gap:8px 12px; }
    .detail .k { color:#9cb0c5; }
  </style>
</head>
<body>
  <div class=\"wrap\">
    <div class=\"surface card panel\">
      <h1>Townhall MVP <span class=\"muted\">v0.0</span></h1>
      <div class=\"muted\">Now live with proposal create/list for rapid iteration on browser-first slices.</div>
      <div class=\"tabs\"><a class=\"pill\" data-route=\"/proposals\" href=\"/proposals\">Proposals</a><a class=\"pill\" data-route=\"/bonds\" href=\"/bonds\">Bonds</a><a class=\"pill\" data-route=\"/activity\" href=\"/activity\">Activity</a></div>
      <div><span class=\"ok\">ONLINE</span> · <code>/healthz</code> · <code>/api/proposals</code> · UTC <span id=\"utc\"></span></div>
    </div>

    <div class=\"surface card panel\">
      <h2>Create proposal</h2>
      <div class=\"grid\">
        <input id=\"title\" placeholder=\"Proposal title\" maxlength=\"140\" />
        <input id=\"creator\" placeholder=\"Creator (human or agent)\" value=\"agent:orchestrator\" maxlength=\"64\" />
      </div>
      <div style=\"margin-top:10px\"><textarea id=\"body\" placeholder=\"Short description\" maxlength=\"2000\"></textarea></div>
      <div class=\"row\" style=\"margin-top:10px\">
        <button id=\"createBtn\">Create</button>
        <span class=\"muted\" id=\"msg\"></span>
      </div>
    </div>

    <div class="surface card">
      <h2>Place bond</h2>
      <div class="grid">
        <input id="bondProposalId" placeholder="Proposal ID" />
        <select id="bondSide"><option value="for">for</option><option value="against">against</option></select>
      </div>
      <div class="grid" style="margin-top:10px">
        <input id="bondAmount" placeholder="Amount (e.g. 10.5)" />
        <input id="bondActor" placeholder="Actor" value="agent:orchestrator" maxlength="128" />
      </div>
      <div class="grid" style="margin-top:10px">
        <select id="bondSource"><option value="agent">agent</option><option value="human">human</option></select>
        <input id="bondKey" placeholder="Idempotency key" maxlength="128" />
      </div>
      <div class="row" style="margin-top:10px">
        <button class="btn primary" id="bondBtn">Place bond</button>
        <span class="muted" id="bondMsg"></span>
      </div>
    </div>

    <div class="surface card panel">
      <h2>Agent command panel</h2>
      <div class="muted">Quick invoke deterministic action endpoints with live result output.</div>
      <div class="grid" style="grid-template-columns: 220px 1fr; margin-top:10px">
        <select id="agentAction">
          <option value="createProposal">createProposal</option>
          <option value="placeBond">placeBond</option>
          <option value="closeProposal">closeProposal</option>
          <option value="upgradeProposalFutarchyReady">upgradeProposalFutarchyReady</option>
        </select>
        <input id="agentProposalId" placeholder="Proposal ID helper (for bond/close)" />
      </div>
      <div style="margin-top:10px"><textarea id="agentPayload" spellcheck="false" placeholder='{"input":{...}}'></textarea></div>
      <div class="row" style="margin-top:10px">
        <button class="btn primary" id="agentRunBtn">Run action</button>
        <span class="muted" id="agentMsg"></span>
      </div>
      <div style="margin-top:10px"><textarea id="agentResult" readonly placeholder="Action response will appear here"></textarea></div>
    </div>

    <div class="surface card panel">
      <div class="row" style="justify-content:space-between"><h2>Proposals</h2><span class="badge" id="count">0</span></div>
      <table class="table" id="tbl">
        <thead><tr><th>ID</th><th>Title</th><th>Status</th><th>Settlement</th><th>Market mode</th><th>For</th><th>Against</th><th>Net</th><th>Creator</th><th>Created</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class=\"surface card panel\">
      <div class=\"row\" style=\"justify-content:space-between\"><h2>Bond totals + participant ledger</h2><span class=\"badge\" id=\"summaryPid\">proposal:-</span></div>
      <div class=\"muted\" id=\"summaryTotals\">for 0 · against 0 · net 0</div>
      <table class=\"table\" id=\"ledgerTbl\">
        <thead><tr><th>Actor</th><th>For</th><th>Against</th><th>Net</th><th>Bonds</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class="surface card">
      <div class="heading"><h2>Bonds</h2><span class="badge" id="bondCount">0</span></div>
      <table class="table" id="bondTbl">
        <thead><tr><th>ID</th><th>Proposal</th><th>Side</th><th>Amount</th><th>Actor</th><th>Source</th><th>Created</th></tr></thead>
        <tbody></tbody>
      </table>
    </div>

    <div class=\"surface card panel\">
      <h2>Proposal detail</h2>
      <div id=\"detailEmpty\" class=\"muted\">Select a proposal from the table.</div>
      <div id=\"detail\" class=\"detail\" style=\"display:none\"></div>
    </div>
  </div>

<script>
const fmt = (s) => new Date(s).toISOString();
const esc = (s) => (s||'').replace(/[&<>\"]/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[m]));

function setActiveTab() {
  const path = location.pathname === '/' ? '/proposals' : location.pathname;
  document.querySelectorAll('.pill[data-route]').forEach((el) => {
    el.classList.toggle('active', el.getAttribute('data-route') === path);
  });
}

function futarchyPlaceholderHtml(p) {
  if (String(p.marketMode || 'standard') !== 'futarchy-ready') return '';
  return `
    <div class="k">Futarchy · Markets</div>
    <div>
      <strong>TODO</strong> connect market pair metadata.<br>
      expected: <code>marketId</code>, <code>forToken</code>, <code>againstToken</code>, <code>liquidityStatus</code>
    </div>
    <div class="k">Futarchy · Outcomes</div>
    <div>
      <strong>TODO</strong> show market-derived probability and spread snapshot.<br>
      expected: <code>pYes</code>, <code>pNo</code>, <code>spreadBps</code>, <code>lastUpdatedAt</code>
    </div>
    <div class="k">Futarchy · Conditions</div>
    <div>
      <strong>TODO</strong> link CTF condition + resolver state.<br>
      expected: <code>conditionId</code>, <code>oracle</code>, <code>resolutionStatus</code>, <code>payoutVector</code>
    </div>
  `;
}

function detailHtml(p) {
  return `
    <div class="k">ID</div><div>#${p.id}</div>
    <div class="k">Title</div><div>${esc(p.title || '')}</div>
    <div class="k">Status</div><div><span class="status ${esc(p.status || '')}">${esc(p.status || '')}</span></div>
    <div class="k">Settlement</div><div><span class="status ${esc(p.settlementStatus || '')}">${esc(p.settlementStatus || 'unsettled')}</span>${p.settledAt ? ` · ${fmt(p.settledAt)}` : ''}</div>
    <div class="k">Market mode</div><div>${esc(p.marketMode || 'standard')}</div>
    <div class="k">Creator</div><div>${esc(p.creator || '')}</div>
    <div class="k">Created</div><div>${fmt(p.createdAt)}</div>
    <div class="k">Updated</div><div>${fmt(p.updatedAt)}</div>
    <div class="k">Tags</div><div>${(p.tags||[]).map(esc).join(', ') || '-'}</div>
    <div class="k">Body</div><div>${esc(p.body || '')}</div>
    ${futarchyPlaceholderHtml(p)}
  `;
}

function selectProposal(id) {
  const rows = Array.from(document.querySelectorAll('#tbl tbody tr[data-id]'));
  rows.forEach((tr) => tr.classList.toggle('active', Number(tr.dataset.id) === Number(id)));
  const p = window.__proposalsById?.[String(id)];
  const detail = document.getElementById('detail');
  const empty = document.getElementById('detailEmpty');
  const summaryPid = document.getElementById('summaryPid');
  const summaryTotals = document.getElementById('summaryTotals');
  const ledgerTbody = document.querySelector('#ledgerTbl tbody');
  if (!p) {
    detail.style.display = 'none';
    empty.style.display = '';
    summaryPid.textContent = 'proposal:-';
    summaryTotals.textContent = 'for 0 · against 0 · net 0';
    ledgerTbody.innerHTML = '<tr><td colspan="5" class="muted">Select a proposal to view ledger.</td></tr>';
    return;
  }
  detail.innerHTML = detailHtml(p);
  detail.style.display = 'grid';
  empty.style.display = 'none';

  const s = window.__bondSummaryByProposal?.[String(id)] || {forTotal:'0', againstTotal:'0', netSignal:'0', participants:[]};
  summaryPid.textContent = `proposal:${id}`;
  summaryTotals.textContent = `for ${s.forTotal} · against ${s.againstTotal} · net ${s.netSignal}`;
  const parts = s.participants || [];
  ledgerTbody.innerHTML = parts.length
    ? parts.map((r) => `<tr><td>${esc(r.actor)}</td><td>${esc(r.forTotal)}</td><td>${esc(r.againstTotal)}</td><td>${esc(r.netSignal)}</td><td>${r.bondCount}</td></tr>`).join('')
    : '<tr><td colspan="5" class="muted">No bonds yet for this proposal.</td></tr>';

  history.replaceState(null, '', `${location.pathname}?proposalId=${encodeURIComponent(String(id))}`);
}

async function load() {
  const [proposalsResp, bondsResp, summaryResp] = await Promise.all([fetch('/api/proposals'), fetch('/api/bonds'), fetch('/api/bonds/summary')]);
  const proposalsJson = await proposalsResp.json();
  const bondsJson = await bondsResp.json();
  const summaryJson = await summaryResp.json();

  const rows = (proposalsJson.proposals || []).slice().sort((a,b)=>String(b.createdAt).localeCompare(String(a.createdAt)));
  window.__proposalsById = Object.fromEntries(rows.map((p) => [String(p.id), p]));
  window.__bondSummaryByProposal = summaryJson.summary || {};
  document.getElementById('count').textContent = rows.length;
  const tbody = document.querySelector('#tbl tbody');
  tbody.innerHTML = rows.map(p => {
    const s = window.__bondSummaryByProposal[String(p.id)] || {forTotal:'0',againstTotal:'0',netSignal:'0'};
    return `\n<tr data-id="${p.id}"><td>${p.id}</td><td>${esc(p.title)}</td><td><span class="status ${esc(p.status)}">${esc(p.status)}</span></td><td><span class="status ${esc(p.settlementStatus || 'unsettled')}">${esc(p.settlementStatus || 'unsettled')}</span></td><td>${esc(p.marketMode || 'standard')}</td><td>${esc(s.forTotal)}</td><td>${esc(s.againstTotal)}</td><td>${esc(s.netSignal)}</td><td>${esc(p.creator||'')}</td><td>${fmt(p.createdAt)}</td></tr>`;
  }).join('');
  tbody.querySelectorAll('tr[data-id]').forEach((tr) => tr.addEventListener('click', () => selectProposal(Number(tr.dataset.id))));

  const bonds = (bondsJson.bonds || []).slice().sort((a,b)=>String(b.createdAt).localeCompare(String(a.createdAt)));
  document.getElementById('bondCount').textContent = bonds.length;
  const bondTbody = document.querySelector('#bondTbl tbody');
  bondTbody.innerHTML = bonds.map((b) => `\n<tr><td>${b.id}</td><td>${b.proposalId}</td><td>${esc(b.side)}</td><td>${esc(b.amount)}</td><td>${esc(b.actor || '')}</td><td>${esc(b.source || '')}</td><td>${fmt(b.createdAt)}</td></tr>`).join('');

  const qid = new URLSearchParams(location.search).get('proposalId');
  const firstId = rows[0] ? rows[0].id : null;
  if (qid && window.__proposalsById[String(qid)]) selectProposal(Number(qid));
  else if (firstId != null) selectProposal(Number(firstId));
  else selectProposal(null);
}

function actionDefaultPayload(action) {
  const pidRaw = document.getElementById('agentProposalId')?.value?.trim();
  const pid = pidRaw ? Number(pidRaw) : 1;
  if (action === 'placeBond') {
    return {
      input: {
        proposalId: Number.isFinite(pid) && pid > 0 ? pid : 1,
        side: 'for',
        amount: '1',
        actor: 'agent:orchestrator',
        source: 'agent',
        idempotencyKey: `agent-panel-${Date.now()}`,
      },
    };
  }
  if (action === 'closeProposal') {
    return { input: { proposalId: Number.isFinite(pid) && pid > 0 ? pid : 1 } };
  }
  if (action === 'upgradeProposalFutarchyReady') {
    return {
      input: {
        proposalId: Number.isFinite(pid) && pid > 0 ? pid : 1,
        requesterRole: 'admin',
        requester: 'agent:orchestrator',
      },
    };
  }
  return {
    input: {
      title: `Agent panel proposal ${new Date().toISOString()}`,
      body: 'Created from agent command panel',
      creator: 'agent:orchestrator',
      status: 'draft',
      marketMode: 'standard',
    },
  };
}

function syncAgentPayloadFromAction() {
  const action = document.getElementById('agentAction')?.value || 'createProposal';
  const payloadEl = document.getElementById('agentPayload');
  if (!payloadEl) return;
  payloadEl.value = JSON.stringify(actionDefaultPayload(action), null, 2);
}

async function runAgentAction() {
  const action = document.getElementById('agentAction').value;
  const msg = document.getElementById('agentMsg');
  const payloadText = document.getElementById('agentPayload').value.trim() || '{}';
  const resultEl = document.getElementById('agentResult');
  let payload;
  try {
    payload = JSON.parse(payloadText);
  } catch (_err) {
    msg.textContent = 'Invalid JSON payload';
    return;
  }
  const r = await fetch(`/api/actions/${encodeURIComponent(action)}`, {
    method: 'POST',
    headers: {'content-type':'application/json'},
    body: JSON.stringify(payload),
  });
  const j = await r.json();
  resultEl.value = JSON.stringify(j, null, 2);
  msg.textContent = r.ok ? `OK (${r.status})` : `Failed (${r.status})`;
  await load();
}

async function createProposal() {
  const title = document.getElementById('title').value.trim();
  const body = document.getElementById('body').value.trim();
  const creator = document.getElementById('creator').value.trim() || 'unknown';
  const msg = document.getElementById('msg');
  if (!title) { msg.textContent = 'Title is required.'; return; }
  const r = await fetch('/api/proposals', {
    method:'POST', headers:{'content-type':'application/json'},
    body: JSON.stringify({title, body, creator, marketMode:'standard'})
  });
  const j = await r.json();
  if (!r.ok) { msg.textContent = j.error || 'Failed'; return; }
  msg.textContent = `Created #${j.proposal.id}`;
  document.getElementById('title').value='';
  document.getElementById('body').value='';
  await load();
}

async function placeBond() {
  const payload = {
    proposalId: Number(document.getElementById('bondProposalId').value.trim()),
    side: document.getElementById('bondSide').value,
    amount: document.getElementById('bondAmount').value.trim(),
    actor: document.getElementById('bondActor').value.trim() || 'unknown',
    source: document.getElementById('bondSource').value,
    idempotencyKey: document.getElementById('bondKey').value.trim(),
  };
  const msg = document.getElementById('bondMsg');
  if (!payload.proposalId || payload.proposalId <= 0) { msg.textContent = 'Proposal ID is required.'; return; }
  const r = await fetch('/api/bonds', {
    method:'POST', headers:{'content-type':'application/json'},
    body: JSON.stringify(payload)
  });
  const j = await r.json();
  if (!r.ok) { msg.textContent = j.error || 'Failed'; return; }
  msg.textContent = `Bond #${j.bond.id} placed`;
  document.getElementById('bondAmount').value='';
  document.getElementById('bondKey').value='';
  await load();
}

document.getElementById('createBtn').addEventListener('click', createProposal);
document.getElementById('bondBtn').addEventListener('click', placeBond);
document.getElementById('agentAction').addEventListener('change', syncAgentPayloadFromAction);
document.getElementById('agentProposalId').addEventListener('input', syncAgentPayloadFromAction);
document.getElementById('agentRunBtn').addEventListener('click', runAgentAction);
document.getElementById('utc').textContent = new Date().toISOString();
setActiveTab();
syncAgentPayloadFromAction();
load();
</script>
</body>
</html>"""


class H(BaseHTTPRequestHandler):
    def _json(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/healthz":
            adapter_info = {"mode": ADAPTER.mode}
            snapshot_file = getattr(ADAPTER, "snapshot_file", None)
            if snapshot_file is not None:
                adapter_info["snapshotFile"] = str(snapshot_file)
                adapter_info["snapshotExists"] = bool(Path(snapshot_file).exists())
            snapshot_url = getattr(ADAPTER, "snapshot_url", None)
            if snapshot_url is not None:
                adapter_info["snapshotUrl"] = str(snapshot_url)
            return self._json(200, {"ok": True, "service": "townhall-mvp", "adapter": adapter_info, "ts": now_iso()})
        if path == "/api/adapter":
            adapter_info = {"mode": ADAPTER.mode}
            snapshot_file = getattr(ADAPTER, "snapshot_file", None)
            if snapshot_file is not None:
                adapter_info["snapshotFile"] = str(snapshot_file)
                adapter_info["snapshotExists"] = bool(Path(snapshot_file).exists())
            snapshot_url = getattr(ADAPTER, "snapshot_url", None)
            if snapshot_url is not None:
                adapter_info["snapshotUrl"] = str(snapshot_url)
            return self._json(200, {"ok": True, "adapter": adapter_info})

        if path == "/api/proposals":
            return self._json(200, {"ok": True, "proposals": load_proposals()})

        if path == "/api/bonds":
            return self._json(200, {"ok": True, "bonds": load_bonds()})

        if path == "/api/bonds/summary":
            proposals = load_proposals()
            bonds = load_bonds()
            summary = compute_bond_summary(proposals, bonds)
            query = parse_qs(parsed.query or "")
            proposal_id_raw = (query.get("proposalId") or [None])[0]
            if proposal_id_raw is not None:
                try:
                    pid = int(str(proposal_id_raw))
                except ValueError:
                    return self._json(400, {"ok": False, "error": "invalid_proposal_id"})
                key = str(pid)
                return self._json(200, {"ok": True, "proposalId": pid, "summary": summary.get(key, {
                    "proposalId": pid, "forTotal": "0", "againstTotal": "0", "netSignal": "0", "participants": []
                })})
            return self._json(200, {"ok": True, "summary": summary})

        if path == "/api/activity":
            query = parse_qs(parsed.query or "")
            limit_raw = (query.get("limit") or ["200"])[0]
            try:
                limit = int(str(limit_raw))
            except ValueError:
                return self._json(400, {"ok": False, "error": "invalid_limit"})
            return self._json(200, {"ok": True, "events": load_activity(limit=limit)})

        if path.startswith("/api/proposals/"):
            pid_raw = path.rsplit("/", 1)[-1]
            try:
                pid = int(pid_raw)
            except ValueError:
                return self._json(400, {"ok": False, "error": "invalid_id"})
            rows = load_proposals()
            row = next((r for r in rows if int(r.get("id", 0)) == pid), None)
            if not row:
                return self._json(404, {"ok": False, "error": "not_found"})
            return self._json(200, {"ok": True, "proposal": row})

        if path in ("", "/", "/proposals", "/bonds", "/activity"):
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        allowed_paths = {
            "/api/proposals",
            "/api/bonds",
            "/api/actions/createProposal",
            "/api/actions/placeBond",
            "/api/actions/closeProposal",
            "/api/actions/upgradeProposalFutarchyReady",
        }
        if path not in allowed_paths:
            self.send_response(404)
            self.end_headers()
            return

        try:
            n = int(self.headers.get("content-length", "0"))
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return self._json(400, {"ok": False, "error": "invalid_json"})

        if path in ("/api/proposals", "/api/actions/createProposal"):
            payload = data
            if path == "/api/actions/createProposal":
                payload = data.get("input") if isinstance(data.get("input"), dict) else data
            rows = load_proposals()
            next_id = (max((int(r.get("id", 0)) for r in rows), default=0) + 1)
            row, err = create_from_payload(payload, next_id)
            if err:
                body = {"ok": False, "error": err}
                if path == "/api/actions/createProposal":
                    body = {"ok": False, "action": "createProposal", "error": err}
                return self._json(400, body)

            rows.append(row)
            save_proposals(rows)
            append_activity_event(
                source="proposal",
                action="created",
                payload={
                    "proposalId": int(row.get("id", 0)),
                    "status": row.get("status"),
                    "creator": row.get("creator"),
                    "title": row.get("title"),
                    "marketMode": row.get("marketMode"),
                },
            )
            if path == "/api/actions/createProposal":
                return self._json(201, {"ok": True, "action": "createProposal", "result": {"proposal": row}})
            return self._json(201, {"ok": True, "proposal": row})

        if path in ("/api/bonds", "/api/actions/placeBond"):
            payload = data
            if path == "/api/actions/placeBond":
                payload = data.get("input") if isinstance(data.get("input"), dict) else data
            proposals = load_proposals()
            bonds = load_bonds()
            next_id = (max((int(r.get("id", 0)) for r in bonds), default=0) + 1)
            row, err = create_bond_from_payload(payload, next_id=next_id, existing_rows=bonds)
            if err:
                body = {"ok": False, "error": err}
                if path == "/api/actions/placeBond":
                    body = {"ok": False, "action": "placeBond", "error": err}
                return self._json(400, body)
            if not any(int(p.get("id", 0)) == int(row.get("proposalId", 0)) for p in proposals):
                body = {"ok": False, "error": "proposal_not_found"}
                if path == "/api/actions/placeBond":
                    body = {"ok": False, "action": "placeBond", "error": "proposal_not_found"}
                return self._json(400, body)

            bonds.append(row)
            save_bonds(bonds)
            append_activity_event(
                source="bond",
                action="placed",
                payload={
                    "bondId": int(row.get("id", 0)),
                    "proposalId": int(row.get("proposalId", 0)),
                    "side": row.get("side"),
                    "amount": row.get("amount"),
                    "actor": row.get("actor"),
                    "source": row.get("source"),
                },
            )
            if path == "/api/actions/placeBond":
                return self._json(201, {"ok": True, "action": "placeBond", "result": {"bond": row}})
            return self._json(201, {"ok": True, "bond": row})

        if path == "/api/actions/upgradeProposalFutarchyReady":
            payload = data.get("input") if isinstance(data.get("input"), dict) else data
            proposal_id_raw = payload.get("proposalId")
            try:
                pid = int(proposal_id_raw)
            except (TypeError, ValueError):
                return self._json(400, {"ok": False, "action": "upgradeProposalFutarchyReady", "error": "proposal_id_required"})

            requester_role = str(payload.get("requesterRole") or "").strip().lower()
            if requester_role not in UPGRADE_ALLOWED_ROLES:
                return self._json(403, {"ok": False, "action": "upgradeProposalFutarchyReady", "error": "forbidden"})

            rows = load_proposals()
            idx = next((i for i, r in enumerate(rows) if int(r.get("id", 0)) == pid), None)
            if idx is None:
                return self._json(404, {"ok": False, "action": "upgradeProposalFutarchyReady", "error": "not_found"})

            previous_mode = rows[idx].get("marketMode")
            updated_row, err = transition_market_mode(rows[idx], "futarchy-ready")
            if err:
                return self._json(400, {"ok": False, "action": "upgradeProposalFutarchyReady", "error": err})

            rows[idx] = updated_row
            save_proposals(rows)
            append_activity_event(
                source="proposal",
                action="market_mode_upgraded",
                payload={
                    "proposalId": int(updated_row.get("id", 0)),
                    "fromMarketMode": previous_mode,
                    "toMarketMode": updated_row.get("marketMode"),
                    "requesterRole": requester_role,
                    "requester": str(payload.get("requester") or "unknown"),
                },
            )
            return self._json(200, {"ok": True, "action": "upgradeProposalFutarchyReady", "result": {"proposal": updated_row}})

        # /api/actions/closeProposal
        payload = data.get("input") if isinstance(data.get("input"), dict) else data
        proposal_id_raw = payload.get("proposalId")
        try:
            pid = int(proposal_id_raw)
        except (TypeError, ValueError):
            return self._json(400, {"ok": False, "action": "closeProposal", "error": "proposal_id_required"})

        rows = load_proposals()
        idx = next((i for i, r in enumerate(rows) if int(r.get("id", 0)) == pid), None)
        if idx is None:
            return self._json(404, {"ok": False, "action": "closeProposal", "error": "not_found"})

        previous_status = rows[idx].get("status")
        updated_row, err = transition_status(rows[idx], "closed")
        if err:
            return self._json(400, {"ok": False, "action": "closeProposal", "error": err})

        rows[idx] = updated_row
        save_proposals(rows)
        append_activity_event(
            source="proposal",
            action="closed",
            payload={
                "proposalId": int(updated_row.get("id", 0)),
                "fromStatus": previous_status,
                "toStatus": updated_row.get("status"),
            },
        )
        return self._json(200, {"ok": True, "action": "closeProposal", "result": {"proposal": updated_row}})

    def do_PATCH(self):
        path = self.path.split("?", 1)[0]
        is_status_patch = path.startswith("/api/proposals/") and path.endswith("/status")
        is_settlement_patch = path.startswith("/api/proposals/") and path.endswith("/settlement")
        if not (is_status_patch or is_settlement_patch):
            self.send_response(404)
            self.end_headers()
            return

        base = path.removesuffix("/status") if is_status_patch else path.removesuffix("/settlement")
        pid_raw = base.rsplit("/", 1)[-1]
        try:
            pid = int(pid_raw)
        except ValueError:
            return self._json(400, {"ok": False, "error": "invalid_id"})

        try:
            n = int(self.headers.get("content-length", "0"))
            data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            return self._json(400, {"ok": False, "error": "invalid_json"})

        rows = load_proposals()
        idx = next((i for i, r in enumerate(rows) if int(r.get("id", 0)) == pid), None)
        if idx is None:
            return self._json(404, {"ok": False, "error": "not_found"})

        if is_status_patch:
            target_status = data.get("status")
            updated_row, err = transition_status(rows[idx], str(target_status or ""))
            if err:
                return self._json(400, {"ok": False, "error": err})

            previous_status = rows[idx].get("status")
            rows[idx] = updated_row
            save_proposals(rows)
            append_activity_event(
                source="proposal",
                action="status_changed",
                payload={
                    "proposalId": int(updated_row.get("id", 0)),
                    "fromStatus": previous_status,
                    "toStatus": updated_row.get("status"),
                },
            )
            return self._json(200, {"ok": True, "proposal": updated_row})

        target_settlement_status = data.get("settlementStatus")
        updated_row, err = transition_settlement_status(rows[idx], str(target_settlement_status or ""))
        if err:
            return self._json(400, {"ok": False, "error": err})

        previous_settlement_status = rows[idx].get("settlementStatus")
        rows[idx] = updated_row
        save_proposals(rows)
        append_activity_event(
            source="proposal",
            action="settlement_changed",
            payload={
                "proposalId": int(updated_row.get("id", 0)),
                "fromSettlementStatus": previous_settlement_status,
                "toSettlementStatus": updated_row.get("settlementStatus"),
                "settledAt": updated_row.get("settledAt"),
            },
        )
        return self._json(200, {"ok": True, "proposal": updated_row})

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    ensure_store()
    ThreadingHTTPServer((HOST, PORT), H).serve_forever()

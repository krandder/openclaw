#!/usr/bin/env node
const http = require('http');
const fs = require('fs');
const path = require('path');

const PORT = Number(process.env.PORT || 3002);
const DATA_PATH = process.env.SNAPSHOT_LINK_QUEUE || path.resolve(__dirname, '../../data/snapshot_link_ops.json');
const HISTORY_PATH = process.env.SNAPSHOT_LINK_HISTORY || path.resolve(__dirname, '../../data/snapshot_link_ops_history.jsonl');
const REGISTRY_ADDRESS = (process.env.SNAPSHOT_LINK_REGISTRY || '0xa6Bc2857906C808bc0041f3A2977F53c6b6b0823').toLowerCase();

const ALLOWED_TRANSITIONS = {
  pending: new Set(['ready_to_sign']),
  ready_to_sign: new Set(['prepared']),
  prepared: new Set(['reviewed']),
  reviewed: new Set(['signed']),
  signed: new Set([]),
};

function readQueueDoc() {
  try {
    const raw = fs.readFileSync(DATA_PATH, 'utf8');
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed)) return { items: parsed };
    if (parsed && Array.isArray(parsed.items)) return parsed;
    return { items: [] };
  } catch (_) {
    return { items: [] };
  }
}

function writeQueueDoc(doc) {
  fs.mkdirSync(path.dirname(DATA_PATH), { recursive: true });
  fs.writeFileSync(DATA_PATH, JSON.stringify(doc, null, 2) + '\n');
}

function appendHistory(entry) {
  fs.mkdirSync(path.dirname(HISTORY_PATH), { recursive: true });
  fs.appendFileSync(HISTORY_PATH, JSON.stringify(entry) + '\n');
}

function readRecentHistory(limit = 20) {
  try {
    const raw = fs.readFileSync(HISTORY_PATH, 'utf8').trim();
    if (!raw) return [];
    const lines = raw.split('\n').filter(Boolean);
    return lines.slice(-Math.max(1, Math.min(200, limit))).map((x) => {
      try { return JSON.parse(x); } catch { return null; }
    }).filter(Boolean).reverse();
  } catch (_) {
    return [];
  }
}

function send(res, code, body, contentType='application/json') {
  res.writeHead(code, { 'content-type': contentType });
  res.end(contentType === 'application/json' ? JSON.stringify(body) : body);
}

function normalizeSnapshotId(v) {
  if (!v) return null;
  let s = String(v).trim().toLowerCase();
  if (!s.startsWith('0x')) return null;
  if (s.length < 66) s = s + '0'.repeat(66 - s.length);
  return s.slice(0, 66);
}

function buildTxPreview(op) {
  const action = String(op.action || '').toLowerCase();
  const snapshotId = normalizeSnapshotId(op.snapshotId);
  const futarchyId = op.futarchyId != null ? String(op.futarchyId) : null;

  if (action === 'upsert' && snapshotId && futarchyId) {
    return { signable: true, to: REGISTRY_ADDRESS, method: 'upsert(bytes32,uint256)', args: [snapshotId, futarchyId], value: '0', review: [`snapshotId=${snapshotId}`, `futarchyId=${futarchyId}`] };
  }
  if (action === 'remove' && snapshotId) {
    return { signable: true, to: REGISTRY_ADDRESS, method: 'removeBySnapshot(bytes32)', args: [snapshotId], value: '0', review: [`snapshotId=${snapshotId}`] };
  }
  return { signable: false, reason: 'unsupported_or_incomplete_op', required: ['action=upsert|remove', 'snapshotId(0x...)', 'futarchyId(required for upsert)'] };
}

function readBody(req) {
  return new Promise((resolve) => {
    let data = '';
    req.on('data', (c) => data += c);
    req.on('end', () => {
      try { resolve(data ? JSON.parse(data) : {}); }
      catch { resolve({}); }
    });
  });
}

function counts(items) {
  return {
    pending: items.filter(x => (x.status || 'pending') === 'pending').length,
    ready: items.filter(x => x.status === 'ready_to_sign').length,
    prepared: items.filter(x => x.status === 'prepared').length,
    reviewed: items.filter(x => x.status === 'reviewed').length,
    signed: items.filter(x => x.status === 'signed').length,
  };
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${PORT}`);

  if (url.pathname === '/health') return send(res, 200, { ok: true, service: 'snapshot-link-signer-dashboard', port: PORT });

  if (url.pathname === '/api/ops') {
    const doc = readQueueDoc();
    return send(res, 200, { ok: true, total: doc.items.length, ...counts(doc.items), items: doc.items });
  }

  if (url.pathname === '/api/ops/history') {
    const limit = Number(url.searchParams.get('limit') || 20);
    const items = readRecentHistory(limit);
    return send(res, 200, { ok: true, count: items.length, items });
  }

  if (url.pathname === '/api/tx-preview') {
    const id = url.searchParams.get('opId');
    const doc = readQueueDoc();
    const op = doc.items.find(x => String(x.id) === String(id));
    if (!op) return send(res, 404, { ok: false, error: 'op_not_found', opId: id });
    return send(res, 200, { ok: true, opId: id, preview: buildTxPreview(op), op });
  }

  if (req.method === 'POST' && url.pathname === '/api/ops/transition') {
    const body = await readBody(req);
    const opId = String(body.opId || '');
    const toStatus = String(body.toStatus || '');
    const actor = String(body.actor || 'dashboard');
    if (!opId || !(toStatus in ALLOWED_TRANSITIONS)) return send(res, 400, { ok: false, error: 'invalid_transition_request' });

    const doc = readQueueDoc();
    const idx = doc.items.findIndex(x => String(x.id) === opId);
    if (idx < 0) return send(res, 404, { ok: false, error: 'op_not_found', opId });

    const prev = String(doc.items[idx].status || 'pending');
    if (!ALLOWED_TRANSITIONS[prev] || !ALLOWED_TRANSITIONS[prev].has(toStatus)) {
      return send(res, 409, { ok: false, error: 'invalid_transition', from: prev, to: toStatus, allowedNext: Array.from(ALLOWED_TRANSITIONS[prev] || []) });
    }

    const ts = new Date().toISOString();
    doc.items[idx].status = toStatus;
    doc.items[idx].updatedAt = ts;
    if (toStatus === 'signed' && !doc.items[idx].signedAt) doc.items[idx].signedAt = ts;
    writeQueueDoc(doc);

    appendHistory({ ts, opId, from: prev, to: toStatus, actor });
    return send(res, 200, { ok: true, opId, from: prev, to: toStatus, item: doc.items[idx] });
  }

  if (url.pathname === '/' || url.pathname === '/index.html') {
    const html = `<!doctype html><html><head><meta charset=\"utf-8\"><title>SnapshotLink Signer Dashboard</title><style>body{font-family:Arial,sans-serif;max-width:1100px;margin:20px auto}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:6px;font-size:12px;vertical-align:top}button{padding:4px 8px}pre{background:#f7f7f7;padding:8px;overflow:auto}code{font-family:monospace}</style></head><body><h1>SnapshotLink signer dashboard</h1><p><button id=\"refreshBtn\">Refresh</button></p><h3>Operations</h3><table><thead><tr><th>id</th><th>status</th><th>action</th><th>tx preview</th><th>next</th></tr></thead><tbody id=\"ops\"></tbody></table><h3>Recent History</h3><pre id=\"hist\">(loading)</pre><script>const NEXT={pending:'ready_to_sign',ready_to_sign:'prepared',prepared:'reviewed',reviewed:'signed'};function esc(v){return String(v??'').replace(/[&<>\"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[m]));}async function transition(opId,toStatus){const r=await fetch('/api/ops/transition',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({opId,toStatus,actor:'ui'})});if(!r.ok){const e=await r.json().catch(()=>({error:'transition_failed'}));alert('transition failed: '+(e.error||r.status));}await loadAll();}async function txPreview(opId){const r=await fetch('/api/tx-preview?opId='+encodeURIComponent(opId));if(!r.ok)return 'n/a';const j=await r.json();if(!j.preview||!j.preview.signable)return 'not signable';return esc(j.preview.method+' '+JSON.stringify(j.preview.args||[]));}async function loadAll(){const ops=await (await fetch('/api/ops')).json();const rows=[];for(const o of (ops.items||[])){const n=NEXT[o.status||'pending'];const preview=await txPreview(o.id);const btn=n?('<button class=\"next-btn\" data-opid=\"'+esc(o.id)+'\" data-next=\"'+esc(n)+'\">'+esc(n)+'</button>'):'-';rows.push('<tr><td>'+esc(o.id)+'</td><td>'+esc(o.status||'pending')+'</td><td>'+esc(o.action||'')+'</td><td><code>'+preview+'</code></td><td>'+btn+'</td></tr>');}document.getElementById('ops').innerHTML=rows.join('')||'<tr><td colspan=5>(none)</td></tr>';document.querySelectorAll('.next-btn').forEach(b=>b.onclick=()=>transition(b.dataset.opid,b.dataset.next));const h=await (await fetch('/api/ops/history?limit=10')).json();document.getElementById('hist').textContent=JSON.stringify(h.items||[],null,2);}document.getElementById('refreshBtn').onclick=loadAll;loadAll();</script></body></html>`;
    return send(res, 200, html, 'text/html; charset=utf-8');
  }

  return send(res, 404, { ok: false, error: 'not_found' });
});

server.listen(PORT, '0.0.0.0', () => {
  console.log(`[snapshot-link-signer-dashboard] listening on :${PORT}`);
});

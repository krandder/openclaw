# T384 — TownHall PR fork/connect: implementation checklist + patch draft

Date: 2026-02-18 (UTC)
Depends on: `docs/t383-bonds-in-proposals-design-mapping.md`

## Objective
Turn the T383 design into an executable patch plan for Townhall MVP so proposals become the aggregation root (`proposal.bonds`) with deterministic mapping from legacy bond rows.

## Implementation checklist (execution order)
1. Extend proposal schema/read model with `arbId` and `bonds` envelope (`proposal-bonds.v1`).
2. Add deterministic mapper utility: legacy bond rows -> canonical bond items, grouped by `arbId`.
3. Recompute proposal bond summaries from item set on each projection pass.
4. Update proposal list/detail serializers:
   - list: `bonds.summary` only by default;
   - detail: full `bonds` payload;
   - `includeBonds=true` to include full items in list.
5. Keep `GET /api/bonds` as compatibility adapter derived from embedded proposal bonds.
6. Add unit tests for:
   - deterministic ordering,
   - strict arbId resolution,
   - summary recomputation correctness,
   - idempotent projection output.

## Draft unified diff (for parent worker apply)

```diff
diff --git a/scripts/townhall_proposal_schema.py b/scripts/townhall_proposal_schema.py
index 5f30aab..a13cbde 100644
--- a/scripts/townhall_proposal_schema.py
+++ b/scripts/townhall_proposal_schema.py
@@ -12,6 +12,52 @@ ALLOWED_STATUSES = {"draft", "active", "closed"}
+ALLOWED_BOND_LANES = {"yes", "no"}
+ALLOWED_BOND_STATUSES = {"active", "outbid", "refundable", "withdrawn", "settled"}
+
+def _default_bonds_envelope(now_ms: int) -> dict:
+    return {
+        "schemaVersion": "proposal-bonds.v1",
+        "items": [],
+        "summary": {
+            "activeYesWei": "0",
+            "activeNoWei": "0",
+            "latestFlipAtMs": now_ms,
+            "resolved": False,
+        },
+        "sourceMode": "mock-file",
+    }
+
+def ensure_proposal_bonds_shape(proposal: dict, now_ms: int) -> dict:
+    out = dict(proposal)
+    out.setdefault("arbId", "")
+    out.setdefault("bonds", _default_bonds_envelope(now_ms))
+    bonds = out["bonds"]
+    bonds.setdefault("schemaVersion", "proposal-bonds.v1")
+    bonds.setdefault("items", [])
+    bonds.setdefault("summary", {
+        "activeYesWei": "0",
+        "activeNoWei": "0",
+        "latestFlipAtMs": now_ms,
+        "resolved": False,
+    })
+    bonds.setdefault("sourceMode", "mock-file")
+    return out
+
+def recompute_bonds_summary(items: list[dict]) -> dict:
+    yes_total = 0
+    no_total = 0
+    latest_flip = 0
+    for row in items:
+        if row.get("status") != "active":
+            continue
+        lane = row.get("lane")
+        amt = int(row.get("amountWei", "0"))
+        if lane == "yes":
+            yes_total += amt
+        elif lane == "no":
+            no_total += amt
+        latest_flip = max(latest_flip, int(row.get("observedAtMs") or 0))
+    return {
+        "activeYesWei": str(yes_total),
+        "activeNoWei": str(no_total),
+        "latestFlipAtMs": latest_flip,
+        "resolved": False,
+    }
+
 def normalize_proposal_payload(payload: dict) -> dict:
@@ -44,6 +90,8 @@ def normalize_proposal_payload(payload: dict) -> dict:
     now_ms = int(time.time() * 1000)
     proposal = {
         "id": pid,
+        "arbId": payload.get("arbId", ""),
         "title": title,
@@ -57,4 +105,5 @@ def normalize_proposal_payload(payload: dict) -> dict:
         "updatedAtMs": now_ms,
+        "bonds": _default_bonds_envelope(now_ms),
     }
     return proposal

diff --git a/scripts/townhall_mvp_server.py b/scripts/townhall_mvp_server.py
index 31be2cf..6dd2199 100644
--- a/scripts/townhall_mvp_server.py
+++ b/scripts/townhall_mvp_server.py
@@ -18,6 +18,8 @@ from townhall_proposal_schema import (
     normalize_proposal_payload,
+    ensure_proposal_bonds_shape,
+    recompute_bonds_summary,
 )
@@ -210,6 +212,42 @@ def _load_proposals() -> list[dict]:
     return proposals
+
+def _attach_legacy_bonds_into_proposals(
+    proposals: list[dict],
+    legacy_bonds: list[dict],
+    arb_id_map: dict[str, str],
+) -> list[dict]:
+    by_arb: dict[str, list[dict]] = {}
+    for idx, row in enumerate(legacy_bonds):
+        arb_id = str(row.get("arbId") or arb_id_map.get(str(row.get("proposalId")), ""))
+        if not arb_id:
+            # strict mode: skip row and keep audit trace in server log
+            continue
+        item = {
+            "bondId": str(row.get("bondId") or f"legacy-{idx}"),
+            "lane": "yes" if str(row.get("side", "")).lower() in {"yes", "for"} else "no",
+            "amountWei": str(row.get("amountWei") or row.get("amount") or "0"),
+            "actor": {"address": str(row.get("actorAddress") or ""), "label": str(row.get("actor") or "")},
+            "status": str(row.get("status") or "active"),
+            "winnerSide": str(row.get("winnerSide") or "unknown"),
+            "payoutConditionId": row.get("payoutConditionId"),
+            "createdAtMs": int(row.get("createdAtMs") or 0),
+            "observedAtMs": int(row.get("observedAtMs") or row.get("createdAtMs") or 0),
+            "txHash": row.get("txHash"),
+        }
+        by_arb.setdefault(arb_id, []).append(item)
+
+    out = []
+    for p in proposals:
+        now_ms = int(time.time() * 1000)
+        q = ensure_proposal_bonds_shape(p, now_ms)
+        arb_id = str(q.get("arbId") or "")
+        items = sorted(by_arb.get(arb_id, []), key=lambda x: (x.get("createdAtMs", 0), x.get("txHash") or "", x.get("bondId", "")))
+        q["bonds"]["items"] = items
+        q["bonds"]["summary"] = recompute_bonds_summary(items)
+        out.append(q)
+    return out
@@ -512,10 +550,20 @@ class Handler(BaseHTTPRequestHandler):
-        if self.path == "/api/proposals":
+        if self.path.startswith("/api/proposals"):
+            include_bonds = "includeBonds=true" in self.path
             proposals = _load_proposals()
+            legacy_bonds = _load_bonds_legacy_rows()
+            proposals = _attach_legacy_bonds_into_proposals(proposals, legacy_bonds, _load_arb_id_map())
+            if not include_bonds:
+                for p in proposals:
+                    p["bonds"] = {
+                        "schemaVersion": p["bonds"]["schemaVersion"],
+                        "summary": p["bonds"]["summary"],
+                        "sourceMode": p["bonds"]["sourceMode"],
+                    }
             return self._json(200, {"items": proposals})
@@ -622,6 +670,10 @@ class Handler(BaseHTTPRequestHandler):
         if self.path == "/api/bonds":
-            return self._json(200, {"items": _load_bonds()})
+            # compatibility view, derived from proposal-embedded bonds
+            proposals = _attach_legacy_bonds_into_proposals(_load_proposals(), _load_bonds_legacy_rows(), _load_arb_id_map())
+            derived = _flatten_bonds_from_proposals(proposals)
+            return self._json(200, {"items": derived, "canonical": False, "source": "proposal.bonds"})
```

## Test additions (draft)
- `scripts/tests/test_townhall_bonds_projection.py`
  - `test_projection_is_deterministic_given_same_inputs`
  - `test_missing_arbid_rows_are_rejected_from_canonical_output`
  - `test_summary_recomputed_from_active_items_only`
  - `test_proposals_list_excludes_full_items_without_includeBonds`

## Risks + controls
- Risk: legacy rows without resolvable `arbId` silently drift.
  - Control: strict drop + explicit log counter + migration report.
- Risk: payload bloat on proposal list route.
  - Control: summary-only default, gated full item inclusion.
- Risk: stale totals from prior cached values.
  - Control: recompute summaries every projection pass.

## Next step for parent worker
Apply/adapt the patch against current `scripts/townhall_mvp_server.py` and `scripts/townhall_proposal_schema.py`, then run unit tests + `scripts/townhall_ci_smoke.sh` for acceptance evidence.

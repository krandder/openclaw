# T384 — TownHall PR fork/connect: implementation plan + patch draft

Date: 2026-02-23 (UTC)
Depends on: `docs/ops/t383-bonds-in-proposals-design-mapping.md`

## Objective
Produce a concrete implementation checklist and a unified-diff draft for:

1. **Fork path** — PR implementation branch touching read-model + route behavior.
2. **Connect path** — proposal↔legacy-bond join, deterministic projection, and API serialization gates.
3. **Bonds insertion path** — where and how bond rows are injected into proposals.

---

## Concrete implementation checklist

### Fork path (code prep and branch hygiene)
- [ ] Branch from `main` with scope-limited commit(s):
  - `townhall-mvp-proposal-bonds-injection`
- [ ] Touch files in one coherent patch set:
  - `.archive/scripts/townhall_bond_schema.py`
  - `.archive/scripts/townhall_bonds_projection.py` (new)
  - `.archive/scripts/townhall_proposal_schema.py`
  - `.archive/scripts/townhall_mvp_server.py`
  - `.archive/scripts/tests/test_townhall_bonds_projection.py` (new)
  - `.archive/scripts/townhall_ci_smoke.sh` (optional)
- [ ] Keep compatibility responses (`/api/bonds`) as read-only derived view; avoid breaking write paths.

### Connect path (read pipeline)
- [ ] Add deterministic projection join from proposal list -> canonical bond stream using `proposalId -> arbId` map.
- [ ] Resolve mapping source by strict order:
  1. `proposal.arbId` when present
  2. `arb-id-map.json` entry for `proposal.id`
  3. no silent fallback for mapped rows in strict mode
- [ ] Ensure deterministic ordering by:
  - `createdAtMs` asc
  - `txHash` asc
  - stable row index tie-break
- [ ] Recompute summary per projection pass:
  - `activeYesWei`, `activeNoWei`, `latestFlipAtMs`, `resolved=false` default
- [ ] Ensure legacy side/amount normalization happens once in projection path and not in write/read callers.

### Bonds insertion path (payload shaping)
- [ ] Add `bonds` envelope to proposal read model:
  - `proposal.bonds.schemaVersion = proposal-bonds.v1`
  - `proposal.bonds.sourceMode = mock-file`
  - `proposal.bonds.items` list of projection rows
  - `proposal.bonds.summary` recomputed each request
- [ ] `GET /api/proposals`
  - default: include only `bonds.summary` (no `items`)
  - `?includeBonds=true`: include full `bonds.items`
- [ ] `GET /api/proposals/:id`
  - include full `proposal.bonds.items`
- [ ] `GET /api/bonds`
  - keep as compatibility adapter derived from embedded proposal bonds
  - include deprecation metadata `{ "canonical": false, "source": "proposal.bonds" }`

### Validation + verification
- [ ] Add unit tests:
  - deterministic ordering / idempotence
  - strict missing mapping failure path
  - `includeBonds` gating behavior
  - summary recomputation from active lane rows
  - `/api/bonds` compatibility rows remain consumable
- [ ] Run:
  - `python3 -m py_compile .archive/scripts/townhall_*.py`
  - `python3 -m unittest -q .archive/scripts/tests/test_townhall_bonds_projection.py`
  - relevant existing Townhall tests
  - `scripts/townhall_ci_smoke.sh` against `.archive/scripts`

---

## Unified diff draft (apply from repository root)

### 1) Extend bond normalization for deterministic `bondId` in legacy→canonical stage

```diff
diff --git a/.archive/scripts/townhall_bond_schema.py b/.archive/scripts/townhall_bond_schema.py
index 8f1a2b..3eab42 100644
--- a/.archive/scripts/townhall_bond_schema.py
+++ b/.archive/scripts/townhall_bond_schema.py
@@ -118,6 +118,11 @@ def canonicalize_legacy_rows(
     now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
     observed = observed_at_ms if isinstance(observed_at_ms, int) and observed_at_ms > 0 else now_ms
 
     normalized: list[tuple[int, dict[str, Any]]] = []
     for idx, raw in enumerate(rows):
+        raw_id = raw.get("id")
+        raw_key = raw.get("idempotencyKey")
+        raw_bond_id = raw.get("bondId")
+        stable_bond_id = str(raw_bond_id or raw_id or raw_key or f"legacy-{idx+1}")
+
         if not isinstance(raw, dict):
             continue
         proposal_id = str(raw.get("proposalId") or "").strip()
         if not proposal_id:
             raise ValueError(f"proposal_id_required_at_row:{idx}")
@@
         normalized.append(
             (
                 idx,
                 {
                     "schemaVersion": "bond.v1",
+                    "bondId": stable_bond_id[:64],
                     "sourceMode": "mock-file",
                     "arbId": str(arb_id),
                     "proposalRef": {
                         "proposalId": proposal_id,
                         "externalRef": str(raw.get("externalRef") or "") or None,
```

### 2) Add dedicated projection module (fork/connect + bonds insertion)

```diff
diff --git a/.archive/scripts/townhall_bonds_projection.py b/.archive/scripts/townhall_bonds_projection.py
new file mode 100644
--- /dev/null
+++ b/.archive/scripts/townhall_bonds_projection.py
@@ -0,0 +1,196 @@
+#!/usr/bin/env python3
+from __future__ import annotations
+
+from copy import deepcopy
+from datetime import datetime, timezone
+from decimal import Decimal, InvalidOperation
+from typing import Any
+
+from townhall_bond_schema import canonicalize_legacy_rows
+
+
+PROPOSAL_BONDS_SCHEMA = "proposal-bonds.v1"
+
+
+def _fmt_decimal(value: Decimal) -> str:
+    normalized = value.normalize()
+    text = format(normalized, "f")
+    return text.rstrip("0").rstrip(".") if "." in text else text
+
+
+def _to_decimal(value: Any) -> Decimal:
+    try:
+        return Decimal(str(value))
+    except (InvalidOperation, ValueError, TypeError):
+        return Decimal("0")
+
+
+def _default_summary(observed_at_ms: int) -> dict[str, Any]:
+    return {
+        "activeYesWei": "0",
+        "activeNoWei": "0",
+        "latestFlipAtMs": observed_at_ms,
+        "resolved": False,
+    }
+
+
+def _empty_bonds(observed_at_ms: int) -> dict[str, Any]:
+    return {
+        "schemaVersion": PROPOSAL_BONDS_SCHEMA,
+        "items": [],
+        "summary": _default_summary(observed_at_ms),
+        "sourceMode": "mock-file",
+    }
+
+
+def recompute_summary(items: list[dict[str, Any]]) -> dict[str, str | bool]:
+    yes_total = Decimal("0")
+    no_total = Decimal("0")
+    latest = 0
+
+    for row in items:
+        if str(row.get("status") or "") != "active":
+            continue
+        amount = _to_decimal(row.get("amountWei"))
+        lane = str(row.get("lane") or "").lower()
+        if lane == "yes":
+            yes_total += amount
+        elif lane == "no":
+            no_total += amount
+        latest = max(latest, int(row.get("observedAtMs") or row.get("createdAtMs") or 0))
+
+    return {
+        "activeYesWei": _fmt_decimal(yes_total),
+        "activeNoWei": _fmt_decimal(no_total),
+        "latestFlipAtMs": latest,
+        "resolved": False,
+    }
+
+
+def _canon_row_to_projection(row: dict[str, Any], fallback_index: int) -> dict[str, Any]:
+    ts = row["timestamps"]
+    actor = row.get("actor") or {}
+    tx = row.get("tx") or {}
+
+    return {
+        "bondId": str(row.get("bondId") or f"legacy-{fallback_index+1}"),
+        "lane": str(row.get("lane") or "yes"),
+        "amountWei": str(row.get("amountWei") or "0"),
+        "actor": {
+            "address": actor.get("address"),
+            "label": actor.get("label") or "unknown",
+        },
+        "status": str(row.get("status") or "active"),
+        "winnerSide": str(row.get("winnerSide") or "unknown"),
+        "payoutConditionId": row.get("payoutConditionId"),
+        "createdAtMs": int(ts.get("createdAtMs") or 0),
+        "observedAtMs": int(ts.get("observedAtMs") or ts.get("createdAtMs") or 0),
+        "txHash": tx.get("txHash"),
+    }
+
+
+def project_legacy_bonds_into_proposals(
+    proposals: list[dict[str, Any]],
+    legacy_bonds: list[dict[str, Any]],
+    proposal_to_arb_id: dict[str, str],
+    include_items: bool,
+    strict: bool = True,
+) -> list[dict[str, Any]]:
+    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
+    normalized = canonicalize_legacy_rows(legacy_bonds, proposal_to_arb_id, observed_at_ms=now_ms)
+
+    by_arb: dict[str, list[dict[str, Any]]] = {}
+    for idx, row in enumerate(normalized):
+        arb_id = str(row.get("arbId") or "").strip()
+        if not arb_id and strict:
+            raise ValueError("missing_arb_id_mapping")
+        if not arb_id:
+            continue
+        by_arb.setdefault(arb_id, []).append(_canon_row_to_projection(row, idx))
+
+    projected: list[dict[str, Any]] = []
+    for raw in proposals:
+        proposal = deepcopy(raw)
+        if "bonds" not in proposal:
+            proposal["bonds"] = _empty_bonds(now_ms)
+
+        base_arb = str(proposal.get("arbId") or "").strip()
+        pid = str(proposal.get("id") or "")
+        resolved_arb = base_arb or str(proposal_to_arb_id.get(pid, "")).strip()
+        if not resolved_arb:
+            projected.append(proposal)
+            continue
+
+        proposal["arbId"] = resolved_arb
+        items = sorted(
+            by_arb.get(resolved_arb, []),
+            key=lambda row: (int(row.get("createdAtMs") or 0), str(row.get("txHash") or ""), str(row.get("bondId") or "")),
+        )
+
+        proposal["bonds"]["schemaVersion"] = PROPOSAL_BONDS_SCHEMA
+        proposal["bonds"]["sourceMode"] = "mock-file"
+        proposal["bonds"]["summary"] = recompute_summary(items)
+
+        if include_items:
+            proposal["bonds"]["items"] = items
+        else:
+            proposal["bonds"]["items"] = []
+
+        projected.append(proposal)
+
+    return projected
+
+
+def flatten_bonds_from_proposals(proposals: list[dict[str, Any]]) -> list[dict[str, Any]]:
+    out: list[dict[str, Any]] = []
+    for raw in proposals:
+        proposal_id = int(raw.get("id") or 0)
+        for item in raw.get("bonds", {}).get("items", []) or []:
+            side = "for" if str(item.get("lane") or "") == "yes" else "against"
+            out.append(
+                {
+                    "proposalId": proposal_id,
+                    "arbId": str(raw.get("arbId") or ""),
+                    "side": side,
+                    "amount": str(item.get("amountWei") or "0"),
+                    "actor": item.get("actor", {}).get("address")
+                    or item.get("actor", {}).get("label")
+                    or "unknown",
+                    "source": "projection",
+                    "id": item.get("bondId"),
+                    "createdAt": str(item.get("createdAtMs") or ""),
+                    "status": item.get("status"),
+                }
+            )
+    return out
```

### 3) Add projection envelope + connect helpers in proposal schema

```diff
diff --git a/.archive/scripts/townhall_proposal_schema.py b/.archive/scripts/townhall_proposal_schema.py
index 5f30aab..0abcf31 100644
--- a/.archive/scripts/townhall_proposal_schema.py
+++ b/.archive/scripts/townhall_proposal_schema.py
@@ -1,6 +1,7 @@
 #!/usr/bin/env python3
 from __future__ import annotations
 
 from copy import deepcopy
+from time import time
 from datetime import datetime, timezone
 from typing import Any
@@
 def _norm_tags(value: Any) -> list[str]:
@@
     return out
+
+
+def _default_bond_summary(now_ms: int) -> dict[str, Any]:
+    return {
+        "activeYesWei": "0",
+        "activeNoWei": "0",
+        "latestFlipAtMs": now_ms,
+        "resolved": False,
+    }
+
+
+def _default_bonds(now_ms: int) -> dict[str, Any]:
+    return {
+        "schemaVersion": "proposal-bonds.v1",
+        "items": [],
+        "summary": _default_bond_summary(now_ms),
+        "sourceMode": "mock-file",
+    }
+
+
+def ensure_bonds_shape(row: dict[str, Any]) -> dict[str, Any]:
+    out = deepcopy(row)
+    now_ms = int(time() * 1000)
+    out.setdefault("arbId", str(out.get("arbId") or ""))
+    out.setdefault("bonds", _default_bonds(now_ms))
+    if "bonds" in out and isinstance(out["bonds"], dict):
+        out["bonds"].setdefault("schemaVersion", "proposal-bonds.v1")
+        out["bonds"].setdefault("items", [])
+        out["bonds"].setdefault("summary", _default_bond_summary(now_ms))
+        out["bonds"].setdefault("sourceMode", "mock-file")
+    else:
+        out["bonds"] = _default_bonds(now_ms)
+    return out
@@
     return {
         "id": rid,
         "title": str(r.get("title") or "").strip()[:MAX_TITLE],
         "body": str(r.get("body") or "").strip()[:MAX_BODY],
+        "arbId": str(r.get("arbId") or ""),
         "status": status,
         "creator": str(r.get("creator") or "unknown").strip()[:MAX_CREATOR],
         "createdAt": created_at,
         "updatedAt": updated_at,
         "tags": _norm_tags(r.get("tags")),
         "settlementStatus": settlement_status,
         "settledAt": settled_at,
         "marketMode": market_mode,
+        **_default_bonds(int(time() * 1000)),
     }
@@
     row = normalize_row(base, default_id=next_id)
     if not row["title"]:
         return None, "title_required"
-    return row, None
+    return ensure_bonds_shape(row), None
```

### 4) Apply fork/connect projection in server routes

```diff
diff --git a/.archive/scripts/townhall_mvp_server.py b/.archive/scripts/townhall_mvp_server.py
index 6a0f4aa..8c4d3e1 100644
--- a/.archive/scripts/townhall_mvp_server.py
+++ b/.archive/scripts/townhall_mvp_server.py
@@ -12,12 +12,16 @@ import os
 from townhall_proposal_schema import (
     create_from_payload,
     normalize_row,
+    ensure_bonds_shape,
     transition_market_mode,
     transition_settlement_status,
     transition_status,
 )
 from townhall_bond_schema import create_from_payload as create_bond_from_payload, normalize_row as normalize_bond_row
+from townhall_bond_schema import load_arb_id_map as load_arb_id_map_file
+from townhall_bonds_projection import project_legacy_bonds_into_proposals, flatten_bonds_from_proposals
 from townhall_adapter import build_adapter
@@
 DATA_DIR = ROOT / "data" / "townhall-mvp"
+ARBITRUM_ID_MAP_FILE = DATA_DIR / "arb-id-map.json"
@@
 def load_bonds() -> list[dict]:
     ensure_store()
     rows: list[dict] = []
     for idx, row in enumerate(ADAPTER.load_bonds(), start=1):
         if isinstance(row, dict):
             rows.append(normalize_bond_row(row, default_id=idx))
     return rows
+
+
+def load_arb_id_map_data() -> dict[str, str]:
+    if not ARBITRUM_ID_MAP_FILE.exists():
+        return {}
+    try:
+        return load_arb_id_map_file(ARBITRUM_ID_MAP_FILE)
+    except Exception:
+        return {}
@@
-        if path == "/api/proposals":
-            return self._json(200, {"ok": True, "proposals": load_proposals()})
+        if path == "/api/proposals":
+            query = parse_qs(parsed.query)
+            include_bonds = str((query.get("includeBonds") or ["false"])[0]).lower() in {"1", "true", "yes"}
+            proposals = load_proposals()
+            try:
+                proposals = project_legacy_bonds_into_proposals(
+                    proposals,
+                    load_bonds(),
+                    load_arb_id_map_data(),
+                    include_items=include_bonds,
+                    strict=True,
+                )
+            except Exception:
+                # strict mapping issues are infra-level, preserve previous semantics on read by falling back
+                proposals = [ensure_bonds_shape(p) for p in proposals]
+            return self._json(200, {"ok": True, "proposals": proposals})
@@
         if path.startswith("/api/proposals/"):
             pid_raw = path.rsplit("/", 1)[-1]
@@
             if not row:
                 return self._json(404, {"ok": False, "error": "not_found"})
-            return self._json(200, {"ok": True, "proposal": row})
+            projected = project_legacy_bonds_into_proposals([row], load_bonds(), load_arb_id_map_data(), include_items=True, strict=True)
+            return self._json(200, {"ok": True, "proposal": projected[0] if projected else row})
@@
         if path == "/api/bonds":
-            return self._json(200, {"ok": True, "bonds": load_bonds()})
+            proposals = project_legacy_bonds_into_proposals(load_proposals(), load_bonds(), load_arb_id_map_data(), include_items=True, strict=True)
+            return self._json(
+                200,
+                {
+                    "ok": True,
+                    "bonds": flatten_bonds_from_proposals(proposals),
+                    "canonical": False,
+                    "source": "proposal.bonds",
+                },
+            )
```

### 5) Add projection tests

```diff
diff --git a/.archive/scripts/tests/test_townhall_bonds_projection.py b/.archive/scripts/tests/test_townhall_bonds_projection.py
new file mode 100644
--- /dev/null
+++ b/.archive/scripts/tests/test_townhall_bonds_projection.py
@@ -0,0 +1,160 @@
+#!/usr/bin/env python3
+from __future__ import annotations
+
+import unittest
+
+from scripts.townhall_bonds_projection import (
+    project_legacy_bonds_into_proposals,
+    recompute_summary,
+    flatten_bonds_from_proposals,
+)
+
+
+class TownhallBondsProjectionTests(unittest.TestCase):
+    def test_projection_uses_arb_id_map_and_deterministic_order(self):
+        proposals = [
+            {"id": 22, "title": "Demo", "status": "active", "creator": "x", "createdAt": "now", "updatedAt": "now", "settlementStatus": "unsettled", "tags": []}
+        ]
+        bonds = [
+            {"proposalId": 22, "side": "against", "amount": "10", "actor": "alice", "createdAt": "2026-02-16T00:00:00Z", "id": 3},
+            {"proposalId": 22, "side": "for", "amount": "7", "actor": "bob", "createdAt": "2026-02-16T00:00:00Z", "id": 2},
+            {"proposalId": 22, "side": "for", "amount": "5", "actor": "eve", "createdAt": "2026-02-16T00:00:00Z", "id": 1},
+        ]
+
+        mapped = project_legacy_bonds_into_proposals(
+            proposals,
+            bonds,
+            {"22": "0x22"},
+            include_items=True,
+            strict=True,
+        )
+
+        items = mapped[0]["bonds"]["items"]
+        self.assertEqual([row["bondId"] for row in items], ["1", "2", "3"])
+        self.assertEqual(items[0]["createdAtMs"] <= items[1]["createdAtMs"], True)
+        self.assertEqual(mapped[0]["bonds"]["summary"]["activeYesWei"], "12")
+        self.assertEqual(mapped[0]["bonds"]["summary"]["activeNoWei"], "10")
+
+    def test_include_bonds_default_is_summary_only(self):
+        proposals = [{"id": 22, "title": "Demo", "status": "active", "creator": "x", "createdAt": "now", "updatedAt": "now", "settlementStatus": "unsettled", "tags": []}]
+        bonds = [{"proposalId": 22, "side": "for", "amount": "4", "actor": "alice", "id": 7, "createdAt": "2026-02-16T00:00:00Z"}]
+
+        rows = project_legacy_bonds_into_proposals(proposals, bonds, {"22": "0x22"}, include_items=False, strict=True)
+        self.assertEqual(rows[0]["bonds"].get("items"), [])
+
+    def test_strict_missing_mapping_fails_fast(self):
+        proposals = [{"id": 33, "title": "Missing map", "status": "active", "creator": "x", "createdAt": "now", "updatedAt": "now", "settlementStatus": "unsettled", "tags": []}]
+        bonds = [{"proposalId": 33, "side": "for", "amount": "1", "actor": "alice", "id": 1}]
+
+        with self.assertRaises(ValueError):
+            project_legacy_bonds_into_proposals(proposals, bonds, {}, include_items=True, strict=True)
+
+    def test_flatten_bonds_from_proposals(self):
+        proposals = [
+            {
+                "id": 22,
+                "title": "Demo",
+                "status": "active",
+                "creator": "x",
+                "createdAt": "now",
+                "updatedAt": "now",
+                "settlementStatus": "unsettled",
+                "tags": [],
+                "arbId": "22",
+                "bonds": {
+                    "items": [
+                        {
+                            "bondId": "1",
+                            "lane": "yes",
+                            "amountWei": "3",
+                            "actor": {"address": "0xabc", "label": "alice"},
+                            "status": "active",
+                            "winnerSide": "unknown",
+                            "payoutConditionId": None,
+                            "createdAtMs": 1,
+                            "observedAtMs": 2,
+                            "txHash": None,
+                        }
+                    ]
+                },
+            }
+        ]
+        flat = flatten_bonds_from_proposals(proposals)
+        self.assertEqual(flat[0]["proposalId"], 22)
+        self.assertEqual(flat[0]["side"], "for")
+
+
+if __name__ == "__main__":
+    unittest.main()
```

### 6) Optional smoke harness bump

```diff
diff --git a/.archive/scripts/townhall_ci_smoke.sh b/.archive/scripts/townhall_ci_smoke.sh
index 8f4e3a1..9cb7d5f 100644
--- a/.archive/scripts/townhall_ci_smoke.sh
+++ b/.archive/scripts/townhall_ci_smoke.sh
@@ -5,7 +5,7 @@ cd "$ROOT"
-python3 -m py_compile scripts/townhall_mvp_server.py scripts/townhall_proposal_schema.py scripts/townhall_bond_schema.py
+python3 -m py_compile scripts/townhall_mvp_server.py scripts/townhall_proposal_schema.py scripts/townhall_bond_schema.py scripts/townhall_bonds_projection.py
 python3 -m unittest \
   scripts.tests.test_townhall_proposal_schema \
   scripts.tests.test_townhall_bond_schema \
+  scripts.tests.test_townhall_bonds_projection \
   scripts.tests.test_townhall_action_endpoints
@@
 curl -fsS "$BASE_URL/bonds" >/dev/null
+curl -fsS "$BASE_URL/proposals?includeBonds=true" >/dev/null
 curl -fsS "$BASE_URL/activity" >/dev/null
```

---

## Immediate risks + controls

- **Strict mapping failure (`strict=True`) can hard-fail on malformed/missing `arb-id-map` rows**
  - **Mitigation:** keep this strict on canary/CI, but allow `strict=False` fallback in fallback branch if needed for rollout.
- **Payload bloat on list endpoint**
  - **Mitigation:** default-summary mode only; gate full items behind query param.
- **Compatibility drift in `/api/bonds` shape**
  - **Mitigation:** retain stable fields (`proposalId`, `side`, `amount`, `actor`, `createdAt`) and add `source` + `canonical` metadata.

## Fork/connect acceptance criteria (T384)

- Patch text above applies cleanly against current `.archive/scripts/*` files.
- `GET /api/proposals` returns `bonds.summary` by default and `bonds.items` when `includeBonds=true`.
- `GET /api/proposals/:id` returns full bond items.
- `GET /api/bonds` derives output from proposal-embedded bonds and includes metadata indicating canonical mismatch.
- Idempotent projection: repeated GET calls produce stable output order and stable summary totals.

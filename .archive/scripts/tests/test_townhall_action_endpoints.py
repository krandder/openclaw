#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib import request

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import townhall_mvp_server as server


class TownhallActionEndpointsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)

        # isolate storage
        server.DATA_DIR = root / "townhall-mvp"
        server.PROPOSALS_FILE = server.DATA_DIR / "proposals.json"
        server.BONDS_FILE = server.DATA_DIR / "bonds.json"
        server.ACTIVITY_FILE = server.DATA_DIR / "activity.jsonl"
        server.ADAPTER = server.build_adapter("mock", server.DATA_DIR)
        server.ensure_store()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        self.base = f"http://127.0.0.1:{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.tmp.cleanup()

    def post(self, path: str, payload: dict):
        req = request.Request(
            f"{self.base}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=2) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except request.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def get(self, path: str):
        req = request.Request(f"{self.base}{path}", method="GET")
        try:
            with request.urlopen(req, timeout=2) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except request.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_create_proposal_action_valid_and_invalid(self):
        status, body = self.post("/api/actions/createProposal", {"input": {"title": ""}})
        self.assertEqual(status, 400)
        self.assertEqual(body["action"], "createProposal")
        self.assertEqual(body["error"], "title_required")

        status, body = self.post("/api/actions/createProposal", {"input": {"title": "Ship feature", "marketMode": "futarchy-ready"}})
        self.assertEqual(status, 201)
        self.assertTrue(body["ok"])
        self.assertEqual(body["action"], "createProposal")
        self.assertEqual(body["result"]["proposal"]["title"], "Ship feature")
        self.assertEqual(body["result"]["proposal"]["marketMode"], "futarchy-ready")

    def test_place_bond_action_invalid_payload(self):
        # seed proposal for proposalId=1
        self.post("/api/actions/createProposal", {"input": {"title": "Townhall test"}})

        status, body = self.post(
            "/api/actions/placeBond",
            {"input": {"proposalId": 1, "side": "maybe", "amount": "10", "idempotencyKey": "k1"}},
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["action"], "placeBond")
        self.assertEqual(body["error"], "invalid_side")

    def test_activity_log_appends_one_event_per_mutation(self):
        status, created = self.post("/api/actions/createProposal", {"input": {"title": "Timeline", "status": "active"}})
        self.assertEqual(status, 201)
        pid = created["result"]["proposal"]["id"]

        status, _ = self.post(
            "/api/actions/placeBond",
            {"input": {"proposalId": pid, "side": "for", "amount": "5", "idempotencyKey": "act-k1"}},
        )
        self.assertEqual(status, 201)

        status, _ = self.post("/api/actions/closeProposal", {"input": {"proposalId": pid}})
        self.assertEqual(status, 200)

        status, body = self.get("/api/activity?limit=10")
        self.assertEqual(status, 200)
        events = body.get("events", [])
        self.assertEqual(len(events), 3)
        self.assertEqual([e.get("action") for e in events], ["closed", "placed", "created"])

    def test_close_proposal_action(self):
        status, created = self.post("/api/actions/createProposal", {"input": {"title": "Close me", "status": "active"}})
        self.assertEqual(status, 201)
        pid = created["result"]["proposal"]["id"]

        status, body = self.post("/api/actions/closeProposal", {"input": {"proposalId": pid}})
        self.assertEqual(status, 200)
        self.assertEqual(body["action"], "closeProposal")
        self.assertEqual(body["result"]["proposal"]["status"], "closed")
        self.assertEqual(body["result"]["proposal"]["settlementStatus"], "unsettled")

    def test_upgrade_proposal_futarchy_ready_requires_role_and_logs_event(self):
        status, created = self.post("/api/actions/createProposal", {"input": {"title": "Upgrade me", "marketMode": "standard"}})
        self.assertEqual(status, 201)
        pid = created["result"]["proposal"]["id"]

        status, body = self.post(
            "/api/actions/upgradeProposalFutarchyReady",
            {"input": {"proposalId": pid, "requesterRole": "member", "requester": "human:viewer"}},
        )
        self.assertEqual(status, 403)
        self.assertEqual(body["action"], "upgradeProposalFutarchyReady")
        self.assertEqual(body["error"], "forbidden")

        status, body = self.post(
            "/api/actions/upgradeProposalFutarchyReady",
            {"input": {"proposalId": pid, "requesterRole": "admin", "requester": "human:steward"}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["action"], "upgradeProposalFutarchyReady")
        self.assertEqual(body["result"]["proposal"]["marketMode"], "futarchy-ready")

        status, activity = self.get("/api/activity?limit=5")
        self.assertEqual(status, 200)
        self.assertEqual(activity["events"][0]["action"], "market_mode_upgraded")
        self.assertEqual(activity["events"][0]["payload"]["requesterRole"], "admin")

    def test_settlement_patch_requires_closed_then_updates(self):
        status, created = self.post("/api/actions/createProposal", {"input": {"title": "Settle me", "status": "active"}})
        self.assertEqual(status, 201)
        pid = created["result"]["proposal"]["id"]

        req = request.Request(
            f"{self.base}/api/proposals/{pid}/settlement",
            data=json.dumps({"settlementStatus": "settled"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="PATCH",
        )
        with self.assertRaises(request.HTTPError) as ctx:
            request.urlopen(req, timeout=2)
        self.assertEqual(ctx.exception.code, 400)

        status, _ = self.post("/api/actions/closeProposal", {"input": {"proposalId": pid}})
        self.assertEqual(status, 200)

        with request.urlopen(req, timeout=2) as resp:
            self.assertEqual(resp.status, 200)
            body = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(body["proposal"]["settlementStatus"], "settled")
        self.assertTrue(body["proposal"]["settledAt"])


if __name__ == "__main__":
    unittest.main()

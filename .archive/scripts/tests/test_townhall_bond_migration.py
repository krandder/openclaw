#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path

from scripts.townhall_bond_schema import canonicalize_legacy_rows, load_arb_id_map


class BondMigrationTests(unittest.TestCase):
    def test_load_arb_id_map(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "map.json"
            p.write_text(
                json.dumps(
                    {
                        "schemaVersion": "arb-id-map.v1",
                        "items": [{"proposalId": "22", "arbId": "120"}],
                    }
                )
            )
            m = load_arb_id_map(p)
            self.assertEqual(m["22"], "120")

    def test_canonicalize_legacy_rows(self):
        rows = [
            {"proposalId": 22, "side": "for", "amount": "10", "actor": "alice", "createdAt": "2026-01-01T00:00:00Z"},
            {"proposalId": 22, "side": "for", "amount": "12", "actor": "bob", "createdAt": "2026-01-01T01:00:00Z"},
            {"proposalId": 22, "side": "against", "amount": "11", "actor": "carol", "createdAt": "2026-01-01T00:30:00Z"},
        ]
        out = canonicalize_legacy_rows(rows, {"22": "22"}, observed_at_ms=1770000000000)
        self.assertEqual(len(out), 3)
        self.assertTrue(all(r["schemaVersion"] == "bond.v1" for r in out))
        self.assertTrue(all(r["sourceMode"] == "mock-file" for r in out))

        yes_rows = [r for r in out if r["lane"] == "yes"]
        no_rows = [r for r in out if r["lane"] == "no"]
        self.assertEqual(sum(1 for r in yes_rows if r["status"] == "active"), 1)
        self.assertEqual(sum(1 for r in no_rows if r["status"] == "active"), 1)

    def test_missing_mapping_is_error(self):
        with self.assertRaises(ValueError):
            canonicalize_legacy_rows([{"proposalId": 99, "side": "for", "amount": "1"}], {"22": "22"})


if __name__ == "__main__":
    unittest.main()

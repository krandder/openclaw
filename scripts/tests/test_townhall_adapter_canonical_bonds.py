#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from townhall_adapter import build_adapter


class AdapterCanonicalBondsTests(unittest.TestCase):
    def test_load_bonds_emits_canonical_when_arb_map_is_set(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "store"
            data_dir.mkdir(parents=True, exist_ok=True)
            bonds_file = data_dir / "bonds.json"
            map_file = data_dir / "arb-id-map.json"

            bonds_file.write_text(
                json.dumps(
                    [
                        {"proposalId": 22, "side": "for", "amount": "3", "actor": "alice", "createdAt": "2026-01-01T00:00:00Z"},
                        {"proposalId": 22, "side": "for", "amount": "5", "actor": "bob", "createdAt": "2026-01-01T01:00:00Z"},
                        {"proposalId": 22, "side": "against", "amount": "2", "actor": "carol", "createdAt": "2026-01-01T00:30:00Z"},
                    ]
                ),
                encoding="utf-8",
            )
            map_file.write_text(
                json.dumps(
                    {
                        "schemaVersion": "arb-id-map.v1",
                        "items": [{"proposalId": "22", "arbId": "120"}],
                    }
                ),
                encoding="utf-8",
            )

            with patch.dict(
                "os.environ",
                {"TOWNHALL_ARB_ID_MAP": str(map_file)},
            ):
                adapter = build_adapter("mock-file", data_dir)
                bonds = adapter.load_bonds()

            self.assertEqual(len(bonds), 3)
            self.assertTrue(all(r["schemaVersion"] == "bond.v1" for r in bonds))
            active = [r for r in bonds if r["status"] == "active"]
            # latest yes and no should be active
            self.assertEqual(len(active), 2)
            self.assertEqual(sum(1 for r in active if r["lane"] == "yes"), 1)
            self.assertEqual(sum(1 for r in active if r["lane"] == "no"), 1)
            self.assertEqual({r["arbId"] for r in active}, {"120"})

    def test_load_bonds_falls_back_to_legacy_shape_without_map(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "store"
            data_dir.mkdir(parents=True, exist_ok=True)
            bonds_file = data_dir / "bonds.json"
            bonds_file.write_text(json.dumps([
                {"proposalId": 1, "side": "for", "amount": "3", "actor": "alice", "createdAt": "2026-01-01T00:00:00Z"}
            ]), encoding="utf-8")

            with patch.dict("os.environ", {}, clear=False):
                adapter = build_adapter("mock-file", data_dir)
                bonds = adapter.load_bonds()

            self.assertEqual(len(bonds), 1)
            self.assertNotIn("schemaVersion", bonds[0])
            self.assertIn("side", bonds[0])
            self.assertEqual(bonds[0]["id"], 1)


if __name__ == "__main__":
    unittest.main()

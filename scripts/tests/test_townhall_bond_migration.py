#!/usr/bin/env python3
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.townhall_bond_schema import create_from_payload, normalize_row
from scripts.townhall_bond_migrate import migrate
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

    def test_migration_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as td:
            in_path = Path(td) / "bonds.json"
            out_path = Path(td) / "bonds.canonical.json"
            map_path = Path(td) / "arb-id-map.json"

            in_path.write_text(json.dumps([
                {"proposalId": "1", "side": "for", "amount": "1", "actor": "alice", "createdAt": "2026-01-01T00:00:00Z"}
            ]))
            map_path.write_text(json.dumps({
                "schemaVersion": "arb-id-map.v1",
                "items": [{"proposalId": "1", "arbId": "1"}]
            }))

            result = migrate(in_path, map_path, out_path=out_path, dry_run=True)
            self.assertTrue(result.ok)
            self.assertEqual(result.count, 1)
            self.assertEqual(result.active_count, 1)
            self.assertFalse(out_path.exists())

    def test_migration_writes_with_backup(self):
        with tempfile.TemporaryDirectory() as td:
            in_path = Path(td) / "bonds.json"
            out_path = Path(td) / "bonds.canonical.json"
            map_path = Path(td) / "arb-id-map.json"

            in_path.write_text(json.dumps([
                {"proposalId": "1", "side": "for", "amount": "1", "actor": "alice", "createdAt": "2026-01-01T00:00:00Z"}
            ]))
            map_path.write_text(json.dumps({
                "schemaVersion": "arb-id-map.v1",
                "items": [{"proposalId": "1", "arbId": "1"}]
            }))
            # initial write
            res = migrate(in_path, map_path, out_path=out_path, dry_run=False)
            self.assertTrue(res.ok)
            self.assertTrue(out_path.exists())
            payload = json.loads(out_path.read_text(encoding='utf-8'))
            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["schemaVersion"], "bond.v1.batch")

            # second run should keep old output as backup
            res2 = migrate(in_path, map_path, out_path=out_path, dry_run=False)
            self.assertTrue(res2.ok)
            backups = sorted(Path(td).glob("bonds.canonical.json*"))
            self.assertTrue(any(".backup." in p.name for p in backups))


class BondSchemaTests(unittest.TestCase):
    def test_normalize_row(self):
        row = normalize_row(
            {
                "id": "3",
                "proposalId": "7",
                "side": "FOR",
                "amount": "10.5000",
                "actor": "agent:ops",
                "source": "AGENT",
                "idempotencyKey": "abc-1",
            },
            default_id=3,
        )
        self.assertEqual(row["id"], 3)
        self.assertEqual(row["proposalId"], 7)
        self.assertEqual(row["side"], "for")
        self.assertEqual(row["amount"], "10.5")
        self.assertEqual(row["source"], "agent")

    def test_create_requires_positive_amount(self):
        row, err = create_from_payload(
            {
                "proposalId": 1,
                "side": "for",
                "amount": "0",
                "actor": "agent:orchestrator",
                "source": "agent",
                "idempotencyKey": "bond-001",
            },
            next_id=1,
            existing_rows=[],
        )
        self.assertIsNone(row)
        self.assertEqual(err, "amount_must_be_positive")

    def test_create_rejects_duplicate_idempotency_key(self):
        existing = [
            {
                "id": 1,
                "proposalId": 2,
                "side": "for",
                "amount": "5",
                "actor": "agent:a",
                "source": "agent",
                "idempotencyKey": "bond-1",
            }
        ]
        row, err = create_from_payload(
            {
                "proposalId": 2,
                "side": "against",
                "amount": "6",
                "actor": "agent:b",
                "source": "agent",
                "idempotencyKey": "bond-1",
            },
            next_id=2,
            existing_rows=existing,
        )
        self.assertIsNone(row)
        self.assertEqual(err, "duplicate_idempotency_key:1")

    def test_create_success(self):
        row, err = create_from_payload(
            {
                "proposalId": 9,
                "side": "against",
                "amount": "12.2500",
                "actor": "kelvin",
                "source": "human",
                "idempotencyKey": "bond-xyz",
            },
            next_id=5,
            existing_rows=[],
        )
        self.assertIsNone(err)
        self.assertEqual(row["id"], 5)
        self.assertEqual(row["proposalId"], 9)
        self.assertEqual(row["side"], "against")
        self.assertEqual(row["amount"], "12.25")
        self.assertEqual(row["source"], "human")
        self.assertTrue(row["createdAt"])


if __name__ == "__main__":
    unittest.main()

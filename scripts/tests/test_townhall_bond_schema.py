#!/usr/bin/env python3
import unittest

from scripts.townhall_bond_schema import create_from_payload, normalize_row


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

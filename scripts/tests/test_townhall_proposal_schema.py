#!/usr/bin/env python3
import unittest

from scripts.townhall_proposal_schema import (
    can_transition,
    create_from_payload,
    normalize_row,
    transition_settlement_status,
    transition_status,
)


class ProposalSchemaTests(unittest.TestCase):
    def test_create_requires_title(self):
        row, err = create_from_payload({"title": "   "}, 1)
        self.assertIsNone(row)
        self.assertEqual(err, "title_required")

    def test_normalize_tags_and_status(self):
        row = normalize_row(
            {
                "id": "4",
                "title": "A",
                "body": "B",
                "status": "DRAFT",
                "creator": "me",
                "tags": [" Gov ", "gov", "risk"],
            },
            default_id=4,
        )
        self.assertEqual(row["id"], 4)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["tags"], ["gov", "risk"])
        self.assertEqual(row["settlementStatus"], "unsettled")
        self.assertIsNone(row["settledAt"])
        self.assertEqual(row["marketMode"], "standard")

    def test_create_populates_required_fields(self):
        row, err = create_from_payload(
            {
                "title": "Hello",
                "body": "World",
                "creator": "agent:orchestrator",
                "tags": ["townhall", "mvp"],
                "marketMode": "futarchy-ready",
            },
            12,
        )
        self.assertIsNone(err)
        self.assertEqual(row["id"], 12)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["tags"], ["townhall", "mvp"])
        self.assertEqual(row["marketMode"], "futarchy-ready")
        self.assertTrue(row["createdAt"])
        self.assertTrue(row["updatedAt"])

    def test_invalid_market_mode_falls_back_to_standard(self):
        row = normalize_row({"id": 9, "title": "M", "marketMode": "beta"}, default_id=9)
        self.assertEqual(row["marketMode"], "standard")

    def test_lifecycle_transition_matrix(self):
        self.assertTrue(can_transition("draft", "active"))
        self.assertTrue(can_transition("draft", "closed"))
        self.assertTrue(can_transition("active", "closed"))
        self.assertFalse(can_transition("active", "draft"))
        self.assertFalse(can_transition("closed", "active"))

    def test_transition_rejects_invalid_hops(self):
        row = normalize_row({"id": 1, "title": "P", "status": "draft"}, default_id=1)
        changed, err = transition_status(row, "draft")
        self.assertIsNone(err)
        self.assertEqual(changed["status"], "draft")

        changed, err = transition_status(row, "active")
        self.assertIsNone(err)
        self.assertEqual(changed["status"], "active")

        changed2, err = transition_status(changed, "draft")
        self.assertIsNone(changed2)
        self.assertEqual(err, "invalid_transition:active->draft")

    def test_settlement_placeholder_states(self):
        draft = normalize_row({"id": 1, "title": "P", "status": "draft"}, default_id=1)
        changed, err = transition_settlement_status(draft, "settled")
        self.assertIsNone(changed)
        self.assertEqual(err, "invalid_settlement_transition:proposal_not_closed")

        closed = normalize_row({"id": 1, "title": "P", "status": "closed"}, default_id=1)
        settled, err = transition_settlement_status(closed, "settled")
        self.assertIsNone(err)
        self.assertEqual(settled["settlementStatus"], "settled")
        self.assertTrue(settled["settledAt"])

        unsettled, err = transition_settlement_status(settled, "unsettled")
        self.assertIsNone(err)
        self.assertEqual(unsettled["settlementStatus"], "unsettled")
        self.assertIsNone(unsettled["settledAt"])


if __name__ == "__main__":
    unittest.main()

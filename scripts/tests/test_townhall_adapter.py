from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from townhall_adapter import build_adapter


class TownhallAdapterTests(unittest.TestCase):
    def test_sx_compatible_reads_snapshot_when_available(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data_dir = root / "store"
            snapshot = root / "sx_snapshot.json"
            snapshot.write_text(
                json.dumps(
                    {
                        "proposals": [
                            {
                                "proposalId": 77,
                                "question": "Ship sx adapter",
                                "description": "Read from snapshot source",
                                "author": "sx:indexer",
                                "status": "active",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            with patch.dict("os.environ", {"TOWNHALL_SX_SNAPSHOT": str(snapshot)}):
                adapter = build_adapter("sx-compatible", data_dir)
                rows = adapter.load_proposals()

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], 77)
            self.assertEqual(rows[0]["title"], "Ship sx adapter")
            self.assertEqual(rows[0]["creator"], "sx:indexer")

    def test_sx_compatible_reads_snapshot_url_when_file_missing(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "store"
            response = MagicMock()
            response.read.return_value = json.dumps(
                {"proposals": [{"id": 8, "title": "Remote snapshot", "creator": "sx:remote"}]}
            ).encode("utf-8")
            mocked_context = MagicMock()
            mocked_context.__enter__.return_value = response
            mocked_context.__exit__.return_value = False

            with patch.dict(
                "os.environ",
                {
                    "TOWNHALL_SX_SNAPSHOT": str(Path(td) / "missing.json"),
                    "TOWNHALL_SX_SNAPSHOT_URL": "https://example.com/snapshot.json",
                },
            ), patch("townhall_adapter.urlopen", return_value=mocked_context) as mocked_urlopen:
                adapter = build_adapter("sx-compatible", data_dir)
                rows = adapter.load_proposals()

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], 8)
            self.assertEqual(rows[0]["title"], "Remote snapshot")
            mocked_urlopen.assert_called_once()

    def test_sx_compatible_falls_back_to_file_store(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td) / "store"
            with patch.dict("os.environ", {"TOWNHALL_SX_SNAPSHOT": str(Path(td) / "missing.json")}):
                adapter = build_adapter("sx-compatible", data_dir)
                adapter.save_proposals([
                    {"id": 1, "title": "local", "body": "", "creator": "mock", "status": "draft", "createdAt": "", "updatedAt": "", "settlementStatus": "unsettled", "tags": []}
                ])
                rows = adapter.load_proposals()

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["title"], "local")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from importer.manifest import load_manifest_for_pdf


class ManifestTests(unittest.TestCase):
    def test_load_manifest_for_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "note.pdf"
            pdf_path.write_bytes(b"pdf")
            pdf_path.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "source_uuid": "abc",
                        "title": "Meeting Notes",
                        "source_modified_ts": 123,
                        "exported_at": "2026-03-28T15:00:00-04:00",
                        "folder_path": "Work/Notes",
                        "document_type": "DocumentType",
                        "source_pdf_present": False,
                    }
                )
            )

            manifest = load_manifest_for_pdf(pdf_path)

            self.assertIsNotNone(manifest)
            assert manifest is not None
            self.assertEqual(manifest.source_uuid, "abc")
            self.assertEqual(manifest.title, "Meeting Notes")
            self.assertEqual(manifest.source_modified_ts, 123)
            self.assertEqual(manifest.exported_at, "2026-03-28T15:00:00-04:00")
            self.assertEqual(manifest.folder_path, "Work/Notes")

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.remarkable.metadata import XochitlMetadataStore


class RemarkableMetadataTests(unittest.TestCase):
    def test_metadata_store_discovers_document_details(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "folder.metadata").write_text(
                json.dumps(
                    {
                        "type": "CollectionType",
                        "visibleName": "Work",
                        "parent": "",
                        "deleted": False,
                    }
                )
            )
            (root / "doc.metadata").write_text(
                json.dumps(
                    {
                        "type": "DocumentType",
                        "visibleName": "Design Review",
                        "parent": "folder",
                        "deleted": False,
                        "lastModified": "1711111111000",
                    }
                )
            )
            (root / "doc.content").write_text(json.dumps({"fileType": "notebook"}))
            (root / "doc.pdf").write_bytes(b"%PDF-1.4")

            documents = XochitlMetadataStore(root).list_documents()

            self.assertEqual(len(documents), 1)
            document = documents[0]
            self.assertEqual(document.title, "Design Review")
            self.assertEqual(document.file_type, "notebook")
            self.assertEqual(document.folder_path_parts, ["Work"])
            self.assertTrue(document.has_content)
            self.assertIsNotNone(document.source_pdf_path)
            self.assertTrue(document.export_stem.startswith("2024-03-22_"))

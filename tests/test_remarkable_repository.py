from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.remarkable.metadata import XochitlMetadataStore


class RemarkableRepositoryTests(unittest.TestCase):
    def test_list_documents_filters_deleted_and_builds_folder_path(self) -> None:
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
                        "visibleName": "Daily Notes",
                        "parent": "folder",
                        "deleted": False,
                        "lastModified": "1711111111",
                    }
                )
            )
            (root / "doc.content").write_text(json.dumps({"fileType": "notebook"}))

            documents = XochitlMetadataStore(root).list_documents()

            self.assertEqual(len(documents), 1)
            self.assertEqual(documents[0].title, "Daily Notes")
            self.assertEqual(documents[0].folder_path_parts, ["Work"])
            self.assertEqual(documents[0].safe_title, "Daily Notes")

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from importer.service import PdfImporter
from importer.state import ImportStateStore


class FakeJoplinClient:
    def __init__(self) -> None:
        self.resources: list[Path] = []
        self.created_notes: list[tuple[str, str, str]] = []
        self.updated_notes: list[tuple[str, str, str, str]] = []
        self.tags: list[tuple[str, str]] = []

    def ensure_notebook(self, title: str) -> str:
        return "folder-1"

    def ensure_tag(self, title: str) -> str:
        return f"tag-{title}"

    def create_resource(self, path: Path) -> str:
        self.resources.append(path)
        return f"resource-{len(self.resources)}"

    def create_note(self, *, parent_id: str, title: str, body: str) -> str:
        self.created_notes.append((parent_id, title, body))
        return "note-1"

    def update_note(self, *, note_id: str, parent_id: str, title: str, body: str) -> str:
        self.updated_notes.append((note_id, parent_id, title, body))
        return note_id

    def attach_tag_to_note(self, tag_id: str, note_id: str) -> None:
        self.tags.append((tag_id, note_id))


class ImporterManifestPipelineTests(unittest.TestCase):
    def test_importer_uses_manifest_and_updates_existing_note_for_changed_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf_path = root / "exported.pdf"
            pdf_path.write_bytes(b"%PDF-1.4 first")
            pdf_path.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "source_uuid": "uuid-1",
                        "title": "Meeting Notes",
                        "source_modified_ts": 1711111111,
                        "exported_at": "2026-03-28T15:00:00-04:00",
                        "folder_path": "Work/Leadership",
                        "document_type": "DocumentType",
                        "source_pdf_present": False,
                    }
                )
            )

            state_store = ImportStateStore(root / "imports.sqlite3")
            client = FakeJoplinClient()
            importer = PdfImporter(pdf_dir=root, state_store=state_store, joplin_client=client, notebook_name="reMarkable")

            first = importer.run()
            pdf_path.write_bytes(b"%PDF-1.4 second")
            second = importer.run()
            state_store.close()

            self.assertEqual(first.imported_count, 1)
            self.assertEqual(second.imported_count, 1)
            self.assertEqual(len(client.created_notes), 1)
            self.assertEqual(len(client.updated_notes), 1)
            self.assertIn("Folder path: Work/Leadership", client.created_notes[0][2])

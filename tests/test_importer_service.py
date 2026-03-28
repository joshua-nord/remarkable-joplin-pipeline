from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from importer.service import PdfImporter
from importer.state import ImportStateStore


class FakeJoplinClient:
    def __init__(self) -> None:
        self.created_resources: list[Path] = []
        self.created_notes: list[tuple[str, str, str]] = []
        self.updated_notes: list[tuple[str, str, str, str]] = []
        self.attached_tags: list[tuple[str, str]] = []

    def ensure_notebook(self, title: str) -> str:
        return f"folder-{title}"

    def ensure_tag(self, title: str) -> str:
        return f"tag-{title}"

    def create_resource(self, path: Path) -> str:
        self.created_resources.append(path)
        return "resource-1"

    def create_note(self, *, parent_id: str, title: str, body: str) -> str:
        self.created_notes.append((parent_id, title, body))
        return "note-1"

    def update_note(self, *, note_id: str, parent_id: str, title: str, body: str) -> str:
        self.updated_notes.append((note_id, parent_id, title, body))
        return note_id

    def attach_tag_to_note(self, tag_id: str, note_id: str) -> None:
        self.attached_tags.append((tag_id, note_id))


class ImporterServiceTests(unittest.TestCase):
    def test_importer_records_state_and_skips_reimport(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            (pdf_dir / "note.pdf").write_bytes(b"test-pdf")

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            first = importer.run()
            second = importer.run()

            self.assertEqual(first.imported_count, 1)
            self.assertEqual(first.skipped_count, 0)
            self.assertEqual(second.imported_count, 0)
            self.assertEqual(second.skipped_count, 1)
            self.assertEqual(len(client.created_notes), 1)
            self.assertEqual(len(client.attached_tags), 2)
            state_store.close()

    def test_state_store_persists_record(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "imports.sqlite3"
            store = ImportStateStore(state_path)
            store.record_import(
                source_key="source-1",
                source_uuid="source-1",
                pdf_sha256="abc",
                file_path="/tmp/file.pdf",
                note_id="note",
                resource_id="resource",
                imported_at="2026-03-28T12:00:00+00:00",
            )
            store.close()

            conn = sqlite3.connect(state_path)
            count = conn.execute("SELECT COUNT(*) FROM imports").fetchone()[0]
            conn.close()
            self.assertEqual(count, 1)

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
        self.notebook_notes: list[dict[str, str]] = []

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

    def list_notes(self, *, parent_id: str) -> list[dict[str, str]]:
        return list(self.notebook_notes)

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

    def test_importer_uses_source_modified_timestamp_for_note_title(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            pdf_path = pdf_dir / "note.pdf"
            pdf_path.write_bytes(b"test-pdf")
            pdf_path.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Meeting Notes","source_modified_ts":1711111111,"exported_at":"2026-03-28T15:00:00-04:00"}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            importer.run()
            state_store.close()

            self.assertEqual(len(client.created_notes), 1)
            self.assertEqual(client.created_notes[0][1], "2024-03-22 08:38 - Meeting Notes")

    def test_importer_updates_existing_note_found_by_source_uuid_when_state_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            pdf_path = pdf_dir / "note.pdf"
            pdf_path.write_bytes(b"test-pdf")
            pdf_path.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Meeting Notes","source_modified_ts":1711111111,"exported_at":"2026-03-28T15:00:00-04:00"}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            client.notebook_notes = [
                {
                    "id": "existing-note-1",
                    "parent_id": "folder-reMarkable-dev",
                    "title": "older title",
                    "body": "Source: reMarkable\nSource UUID: uuid-1\nImported: old",
                }
            ]
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            result = importer.run()
            recovered = state_store.get_import("uuid-1")
            state_store.close()

            self.assertEqual(result.imported_count, 1)
            self.assertEqual(len(client.created_notes), 0)
            self.assertEqual(len(client.updated_notes), 1)
            self.assertEqual(client.updated_notes[0][0], "existing-note-1")
            self.assertIsNotNone(recovered)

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

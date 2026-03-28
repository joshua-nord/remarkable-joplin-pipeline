from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from importer.service import PdfImporter
from importer.state import ImportStateStore
from importer.duplicate_report import find_duplicate_notes_by_source_uuid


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
        return f"resource-{len(self.created_resources)}"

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
                    "created_time": 100,
                    "updated_time": 200,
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

    def test_importer_updates_tracked_note_when_export_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            pdf_path = pdf_dir / "note.pdf"
            pdf_path.write_bytes(b"first-version")
            pdf_path.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Meeting Notes","source_modified_ts":1711111111}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            first = importer.run()
            pdf_path.write_bytes(b"second-version")
            second = importer.run()
            record = state_store.get_import("uuid-1")
            state_store.close()

            self.assertEqual(first.imported_count, 1)
            self.assertEqual(second.imported_count, 1)
            self.assertEqual(len(client.created_notes), 1)
            self.assertEqual(len(client.updated_notes), 1)
            self.assertIsNotNone(record)
            self.assertEqual(record.note_id, "note-1")
            self.assertEqual(record.resource_id, "resource-2")

    def test_importer_skips_unchanged_export_after_recovering_existing_note(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            pdf_path = pdf_dir / "note.pdf"
            pdf_path.write_bytes(b"test-pdf")
            pdf_path.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Meeting Notes","source_modified_ts":1711111111}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            client.notebook_notes = [
                {
                    "id": "existing-note-1",
                    "parent_id": "folder-reMarkable-dev",
                    "title": "older title",
                    "body": "Source: reMarkable\nSource UUID: uuid-1\nImported: old",
                    "created_time": 100,
                    "updated_time": 200,
                }
            ]
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            first = importer.run()
            second = importer.run()
            state_store.close()

            self.assertEqual(first.imported_count, 1)
            self.assertEqual(second.imported_count, 0)
            self.assertEqual(second.skipped_count, 1)
            self.assertEqual(len(client.created_notes), 0)
            self.assertEqual(len(client.updated_notes), 1)

    def test_importer_recovers_oldest_duplicate_note_when_multiple_notes_match_source_uuid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()
            pdf_path = pdf_dir / "note.pdf"
            pdf_path.write_bytes(b"test-pdf")
            pdf_path.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Meeting Notes","source_modified_ts":1711111111}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            client.notebook_notes = [
                {
                    "id": "note-newer",
                    "parent_id": "folder-reMarkable-dev",
                    "title": "newer duplicate",
                    "body": "Source: reMarkable\nSource UUID: uuid-1\nImported: old",
                    "created_time": 200,
                    "updated_time": 500,
                },
                {
                    "id": "note-older",
                    "parent_id": "folder-reMarkable-dev",
                    "title": "older duplicate",
                    "body": "Source: reMarkable\nSource UUID: uuid-1\nImported: old",
                    "created_time": 100,
                    "updated_time": 300,
                },
            ]
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            result = importer.run()
            state_store.close()

            self.assertEqual(result.imported_count, 1)
            self.assertEqual(len(client.created_notes), 0)
            self.assertEqual(len(client.updated_notes), 1)
            self.assertEqual(client.updated_notes[0][0], "note-older")

    def test_duplicate_report_groups_matching_source_uuid_notes(self) -> None:
        duplicates = find_duplicate_notes_by_source_uuid(
            [
                {"id": "note-1", "body": "Source UUID: uuid-1", "title": "A"},
                {"id": "note-2", "body": "Source UUID: uuid-1", "title": "B"},
                {"id": "note-3", "body": "Source UUID: uuid-2", "title": "C"},
                {"id": "note-4", "body": "no source uuid here", "title": "D"},
            ]
        )

        self.assertEqual(sorted(duplicates.keys()), ["uuid-1"])
        self.assertEqual([note["id"] for note in duplicates["uuid-1"]], ["note-1", "note-2"])

    def test_importer_ignores_stale_export_when_multiple_pdfs_share_source_uuid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_dir = tmp_path / "exported"
            pdf_dir.mkdir()

            old_pdf = pdf_dir / "2023-10-26_13-31__Quick sheets__uuid-1.pdf"
            old_pdf.write_bytes(b"old-pdf")
            old_pdf.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Quick sheets","source_modified_ts":1698327060,"exported_at":"2026-03-28T22:44:00+00:00"}'
            )

            new_pdf = pdf_dir / "2026-03-28_22-45__Quick sheets__uuid-1.pdf"
            new_pdf.write_bytes(b"new-pdf")
            new_pdf.with_suffix(".json").write_text(
                '{"source_uuid":"uuid-1","title":"Quick sheets","source_modified_ts":1774737900,"exported_at":"2026-03-28T22:54:00+00:00"}'
            )

            state_store = ImportStateStore(tmp_path / "state.sqlite3")
            client = FakeJoplinClient()
            importer = PdfImporter(
                pdf_dir=pdf_dir,
                state_store=state_store,
                joplin_client=client,
                notebook_name="reMarkable-dev",
            )

            result = importer.run()
            record = state_store.get_import("uuid-1")
            state_store.close()

            self.assertEqual(result.imported_count, 1)
            self.assertEqual(len(client.created_resources), 1)
            self.assertEqual(client.created_resources[0], new_pdf)
            self.assertEqual(client.created_notes[0][1], "2026-03-28 18:45 - Quick sheets")
            self.assertIsNotNone(record)
            self.assertEqual(record.file_path, str(new_pdf))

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

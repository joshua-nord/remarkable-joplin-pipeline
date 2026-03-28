from __future__ import annotations

import hashlib
import logging
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from importer.exceptions import JoplinApiError
from importer.manifest import load_manifest_for_pdf
from importer.models import ImportCandidate, ImportResult
from importer.state import ImportStateStore
from joplin.client import JoplinClient

logger = logging.getLogger(__name__)


class PdfImporter:
    def __init__(
        self,
        *,
        pdf_dir: Path,
        state_store: ImportStateStore,
        joplin_client: JoplinClient,
        notebook_name: str,
    ) -> None:
        self.pdf_dir = pdf_dir
        self.state_store = state_store
        self.joplin_client = joplin_client
        self.notebook_name = notebook_name

    def run(self) -> ImportResult:
        if not self.pdf_dir.exists():
            logger.info("PDF scan directory does not exist yet: %s", self.pdf_dir)
            return ImportResult()

        result = ImportResult()
        notebook_id = self.joplin_client.ensure_notebook(self.notebook_name)
        existing_notes_by_source_uuid = self._existing_notes_by_source_uuid(notebook_id)
        tag_ids = [
            self.joplin_client.ensure_tag("remarkable"),
            self.joplin_client.ensure_tag("handwritten"),
        ]

        for candidate in self._scan_candidates():
            existing = self.state_store.get_import(candidate.source_key)
            if existing is None and candidate.source_uuid:
                existing_note = self._select_recovery_note(existing_notes_by_source_uuid.get(candidate.source_uuid, []))
                if existing_note is not None:
                    note_title = self._note_title(candidate)
                    existing = self._recovered_import_record(
                        candidate=candidate,
                        note_id=existing_note["id"],
                        note_title=note_title,
                    )
            if existing is not None and existing.pdf_sha256 == candidate.sha256:
                result.skipped_count += 1
                logger.debug("Skipping already imported export: %s", candidate.path)
                continue

            try:
                imported_at = datetime.now().astimezone()
                note_title = self._note_title(candidate)
                note_body = self._note_body(candidate, imported_at)

                resource_id = self.joplin_client.create_resource(candidate.path)
                if existing is not None:
                    note_id = self._upsert_note(
                        existing.note_id,
                        notebook_id,
                        note_title,
                        note_body,
                        resource_id,
                    )
                else:
                    note_id = self.joplin_client.create_note(
                        parent_id=notebook_id,
                        title=note_title,
                        body=f"{note_body}\n\nAttachment: [PDF](:/{resource_id})",
                    )

                for tag_id in tag_ids:
                    self.joplin_client.attach_tag_to_note(tag_id, note_id)

                self.state_store.record_import(
                    source_key=candidate.source_key,
                    source_uuid=candidate.source_uuid,
                    pdf_sha256=candidate.sha256,
                    file_path=str(candidate.path),
                    note_id=note_id,
                    resource_id=resource_id,
                    imported_at=imported_at.isoformat(),
                )
                result.imported_count += 1
                logger.info("Imported PDF into Joplin: %s", candidate.path)
            except JoplinApiError as exc:
                result.failed_count += 1
                logger.error("Failed to import %s: %s", candidate.path, exc)

        return result

    def _scan_candidates(self) -> list[ImportCandidate]:
        candidates: list[ImportCandidate] = []
        for path in sorted(p for p in self.pdf_dir.rglob("*.pdf") if p.is_file()):
            stat = path.stat()
            manifest = load_manifest_for_pdf(path)
            source_modified_ts = manifest.source_modified_ts if manifest and manifest.source_modified_ts > 0 else int(stat.st_mtime)
            candidates.append(
                ImportCandidate(
                    path=path,
                    sha256=self._sha256(path),
                    title=manifest.title if manifest else path.stem,
                    source_modified_ts=source_modified_ts,
                    source_uuid=manifest.source_uuid if manifest else None,
                    exported_at=manifest.exported_at if manifest else None,
                    folder_path=manifest.folder_path if manifest else None,
                    document_type=manifest.document_type if manifest else None,
                    source_pdf_present=manifest.source_pdf_present if manifest else None,
                )
            )
        return self._dedupe_candidates(candidates)

    def _dedupe_candidates(self, candidates: list[ImportCandidate]) -> list[ImportCandidate]:
        by_source_key: dict[str, ImportCandidate] = {}
        for candidate in candidates:
            existing = by_source_key.get(candidate.source_key)
            if existing is None:
                by_source_key[candidate.source_key] = candidate
                continue

            winner = max((existing, candidate), key=self._candidate_preference_key)
            if winner is not existing:
                logger.info(
                    "Ignoring superseded export for source %s: keeping %s instead of %s",
                    candidate.source_key,
                    winner.path,
                    existing.path,
                )
                by_source_key[candidate.source_key] = winner
            else:
                logger.info(
                    "Ignoring superseded export for source %s: keeping %s instead of %s",
                    candidate.source_key,
                    existing.path,
                    candidate.path,
                )

        return sorted(by_source_key.values(), key=lambda candidate: str(candidate.path))

    def _note_title(self, candidate: ImportCandidate) -> str:
        title_dt = self._preferred_timestamp(candidate)
        return f"{title_dt.strftime('%Y-%m-%d %H:%M')} - {candidate.title}"

    def _note_body(self, candidate: ImportCandidate, imported_at: datetime) -> str:
        exported_value = candidate.exported_at or datetime.fromtimestamp(candidate.source_modified_ts).astimezone().isoformat()
        lines = [
            "Source: reMarkable",
            f"Original title: {candidate.title}",
            f"Source UUID: {candidate.source_uuid or 'unknown'}",
            f"Exported: {exported_value}",
            f"Imported: {imported_at.isoformat()}",
            f"Folder path: {candidate.folder_path or '(root)'}",
        ]
        if candidate.document_type:
            lines.append(f"Document type: {candidate.document_type}")
        return "\n".join(lines)

    def _upsert_note(
        self,
        note_id: str,
        notebook_id: str,
        note_title: str,
        note_body: str,
        resource_id: str,
    ) -> str:
        try:
            return self.joplin_client.update_note(
                note_id=note_id,
                parent_id=notebook_id,
                title=note_title,
                body=f"{note_body}\n\nAttachment: [PDF](:/{resource_id})",
            )
        except JoplinApiError:
            return self.joplin_client.create_note(
                parent_id=notebook_id,
                title=note_title,
                body=f"{note_body}\n\nAttachment: [PDF](:/{resource_id})",
            )

    @staticmethod
    def _preferred_timestamp(candidate: ImportCandidate) -> datetime:
        if candidate.source_modified_ts > 0:
            return datetime.fromtimestamp(candidate.source_modified_ts).astimezone()
        if candidate.exported_at:
            try:
                return datetime.fromisoformat(candidate.exported_at)
            except ValueError:
                pass
        return datetime.now().astimezone()

    @classmethod
    def _candidate_preference_key(cls, candidate: ImportCandidate) -> tuple[int, float, str]:
        return (
            candidate.source_modified_ts,
            cls._exported_at_timestamp(candidate.exported_at),
            str(candidate.path),
        )

    @staticmethod
    def _exported_at_timestamp(value: str | None) -> float:
        if not value:
            return 0.0
        try:
            return datetime.fromisoformat(value).timestamp()
        except ValueError:
            return 0.0

    def _existing_notes_by_source_uuid(self, notebook_id: str) -> dict[str, list[dict[str, Any]]]:
        notes_by_source_uuid: dict[str, list[dict[str, Any]]] = defaultdict(list)
        list_notes = getattr(self.joplin_client, "list_notes", None)
        if list_notes is None:
            return notes_by_source_uuid
        for note in list_notes(parent_id=notebook_id):
            body = note.get("body", "")
            source_uuid = self._source_uuid_from_note_body(body)
            if source_uuid:
                notes_by_source_uuid[source_uuid].append(note)
        return notes_by_source_uuid

    def _select_recovery_note(self, notes: list[dict[str, Any]]) -> dict[str, Any] | None:
        if not notes:
            return None
        if len(notes) > 1:
            note_ids = ", ".join(note["id"] for note in notes)
            logger.warning(
                "Multiple Joplin notes matched the same Source UUID; reusing the oldest note to avoid growing duplicates: %s",
                note_ids,
            )
        # Deterministic duplicate recovery keeps state drift from selecting a different
        # note on each run and preserves the oldest original note when duplicates exist.
        return sorted(notes, key=self._recovery_sort_key)[0]

    def _recovered_import_record(self, *, candidate: ImportCandidate, note_id: str, note_title: str):
        logger.info(
            "Recovered existing Joplin note for source UUID %s; updating state instead of creating a duplicate",
            candidate.source_uuid,
        )
        return self.state_store.upsert_recovered_import(
            source_key=candidate.source_key,
            source_uuid=candidate.source_uuid,
            pdf_sha256="",
            file_path=str(candidate.path),
            note_id=note_id,
            resource_id="",
            imported_at=datetime.now().astimezone().isoformat(),
        )

    @staticmethod
    def _source_uuid_from_note_body(body: str) -> str | None:
        prefix = "Source UUID: "
        for line in body.splitlines():
            if line.startswith(prefix):
                value = line[len(prefix):].strip()
                return value if value and value != "unknown" else None
        return None

    @staticmethod
    def _recovery_sort_key(note: dict[str, Any]) -> tuple[int, int, str]:
        created_time = PdfImporter._note_timestamp_value(note, "user_created_time", "created_time")
        updated_time = PdfImporter._note_timestamp_value(note, "user_updated_time", "updated_time")
        return (created_time, updated_time, note["id"])

    @staticmethod
    def _note_timestamp_value(note: dict[str, Any], *fields: str) -> int:
        for field in fields:
            value = note.get(field)
            if isinstance(value, int):
                return value
            if isinstance(value, str):
                try:
                    return int(value)
                except ValueError:
                    continue
        return 0

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

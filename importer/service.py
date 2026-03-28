from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from pathlib import Path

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
        tag_ids = [
            self.joplin_client.ensure_tag("remarkable"),
            self.joplin_client.ensure_tag("handwritten"),
        ]

        for candidate in self._scan_candidates():
            if self.state_store.has_hash(candidate.sha256):
                result.skipped_count += 1
                logger.debug("Skipping already imported PDF: %s", candidate.path)
                continue

            imported_at = datetime.now().astimezone()
            note_title = f"{datetime.fromtimestamp(candidate.source_modified_ts).strftime('%Y-%m-%d %H:%M')} - {candidate.title}"
            note_body = "\n".join(
                [
                    "Source: reMarkable",
                    f"Imported: {imported_at.isoformat()}",
                    f"Original title: {candidate.title}",
                    f"Source UUID: {candidate.source_uuid or 'unknown'}",
                ]
            )

            resource_id = self.joplin_client.create_resource(candidate.path)
            note_id = self.joplin_client.create_note(
                parent_id=notebook_id,
                title=note_title,
                body=f"{note_body}\n\nAttachment: [PDF](:/{resource_id})",
            )

            for tag_id in tag_ids:
                self.joplin_client.attach_tag_to_note(tag_id, note_id)

            self.state_store.record_import(
                sha256=candidate.sha256,
                file_path=str(candidate.path),
                source_modified_ts=candidate.source_modified_ts,
                note_id=note_id,
                resource_id=resource_id,
                imported_at=imported_at.isoformat(),
            )
            result.imported_count += 1
            logger.info("Imported PDF into Joplin: %s", candidate.path)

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
                )
            )
        return candidates

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

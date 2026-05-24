from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ImportCandidate:
    path: Path
    sha256: str
    title: str
    source_modified_ts: int
    source_uuid: str | None = None
    exported_at: str | None = None
    folder_path: str | None = None
    document_type: str | None = None
    source_pdf_present: bool | None = None

    @property
    def source_key(self) -> str:
        return self.source_uuid or self.sha256


@dataclass(slots=True)
class ImportResult:
    imported_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0


@dataclass(slots=True)
class PipelineResult:
    synced: bool = False
    sync_skipped: bool = False
    sync_failed: bool = False
    discovered_documents: int = 0
    exported_count: int = 0
    export_skipped_count: int = 0
    imported_count: int = 0
    import_skipped_count: int = 0
    import_failed_count: int = 0
    export_failures: int = 0

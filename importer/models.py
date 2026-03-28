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


@dataclass(slots=True)
class ImportResult:
    imported_count: int = 0
    skipped_count: int = 0


@dataclass(slots=True)
class PipelineResult:
    synced: bool = False
    exported_count: int = 0
    imported_count: int = 0
    skipped_count: int = 0
    export_failures: int = 0

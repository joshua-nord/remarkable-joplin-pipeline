from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ExportManifest:
    source_uuid: str | None
    title: str
    source_modified_ts: int
    exported_at: str | None
    folder_path: str | None
    document_type: str | None
    source_pdf_present: bool | None


def load_manifest_for_pdf(pdf_path: Path) -> ExportManifest | None:
    manifest_path = pdf_path.with_suffix(".json")
    if not manifest_path.exists():
        return None

    payload = json.loads(manifest_path.read_text())
    return ExportManifest(
        source_uuid=payload.get("source_uuid"),
        title=payload.get("title", pdf_path.stem),
        source_modified_ts=int(payload.get("source_modified_ts", int(pdf_path.stat().st_mtime))),
        exported_at=payload.get("exported_at"),
        folder_path=payload.get("folder_path"),
        document_type=payload.get("document_type"),
        source_pdf_present=payload.get("source_pdf_present"),
    )

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RemarkableDocument:
    uuid: str
    title: str
    document_type: str
    file_type: str | None
    last_modified_ts: int
    folder_path_parts: list[str]
    metadata_path: Path
    content_path: Path | None
    bundle_path: Path
    source_pdf_path: Path | None
    has_content: bool

    @property
    def safe_title(self) -> str:
        return sanitize_filename(self.title)

    @property
    def export_stem(self) -> str:
        timestamp = "unknown-date"
        if self.last_modified_ts > 0:
            from datetime import datetime

            timestamp = datetime.fromtimestamp(self.last_modified_ts).strftime("%Y-%m-%d_%H-%M")
        return f"{timestamp}__{self.safe_title}__{self.uuid[:8]}"

    @property
    def rm2pdf_input_path(self) -> Path:
        if self.file_type == "pdf" and self.source_pdf_path is not None:
            return self.source_pdf_path
        return self.bundle_path

    @property
    def exportable(self) -> bool:
        return self.document_type == "DocumentType" and self.has_content


class XochitlMetadataStore:
    def __init__(self, xochitl_dir: Path) -> None:
        self.xochitl_dir = xochitl_dir

    def list_documents(self) -> list[RemarkableDocument]:
        metadata_by_id = self._load_metadata()
        content_by_id = self._load_content()
        documents: list[RemarkableDocument] = []

        for uuid, metadata in metadata_by_id.items():
            if metadata.get("deleted"):
                continue
            if metadata.get("type") != "DocumentType":
                continue

            content_path = self.xochitl_dir / f"{uuid}.content"
            source_pdf_path = self.xochitl_dir / f"{uuid}.pdf"
            content_payload = content_by_id.get(uuid, {})
            documents.append(
                RemarkableDocument(
                    uuid=uuid,
                    title=str(metadata.get("visibleName", uuid)),
                    document_type=str(metadata.get("type", "unknown")),
                    file_type=_optional_string(content_payload.get("fileType")),
                    last_modified_ts=_normalize_timestamp(metadata.get("lastModified")),
                    folder_path_parts=self._folder_parts(metadata_by_id, metadata),
                    metadata_path=self.xochitl_dir / f"{uuid}.metadata",
                    content_path=content_path if content_path.exists() else None,
                    bundle_path=self.xochitl_dir / uuid,
                    source_pdf_path=source_pdf_path if source_pdf_path.exists() else None,
                    has_content=content_path.exists(),
                )
            )

        documents.sort(key=lambda document: (document.folder_path_parts, document.title.casefold()))
        logger.info("Discovered %s document(s) in mirrored xochitl data", len(documents))
        return documents

    def _load_metadata(self) -> dict[str, dict[str, Any]]:
        return self._load_json_files("*.metadata")

    def _load_content(self) -> dict[str, dict[str, Any]]:
        return self._load_json_files("*.content")

    def _load_json_files(self, pattern: str) -> dict[str, dict[str, Any]]:
        payloads: dict[str, dict[str, Any]] = {}
        for path in sorted(self.xochitl_dir.glob(pattern)):
            try:
                payloads[path.stem] = json.loads(path.read_text())
            except json.JSONDecodeError:
                logger.warning("Skipping invalid JSON file: %s", path)
        return payloads

    def _folder_parts(self, metadata_by_id: dict[str, dict[str, Any]], metadata: dict[str, Any]) -> list[str]:
        parts: list[str] = []
        parent_id = metadata.get("parent")
        while parent_id and parent_id in metadata_by_id:
            parent = metadata_by_id[parent_id]
            if parent.get("type") != "CollectionType" or parent.get("deleted"):
                break
            parts.append(sanitize_filename(str(parent.get("visibleName", parent_id))))
            parent_id = parent.get("parent")
        parts.reverse()
        return parts


def sanitize_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip()
    return cleaned or "untitled"


def _normalize_timestamp(value: object) -> int:
    if value is None:
        return 0

    parsed = int(str(value))
    if parsed > 10_000_000_000:
        return parsed // 1000
    return parsed


def _optional_string(value: object) -> str | None:
    if value in (None, ""):
        return None
    return str(value)

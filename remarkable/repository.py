from __future__ import annotations

import json
import re
from pathlib import Path

from remarkable.models import RemarkableDocument


class RemarkableRepository:
    def __init__(self, xochitl_dir: Path) -> None:
        self.xochitl_dir = xochitl_dir

    def list_documents(self) -> list[RemarkableDocument]:
        metadata_by_id = self._load_metadata()
        documents: list[RemarkableDocument] = []

        for uuid, metadata in metadata_by_id.items():
            if metadata.get("deleted"):
                continue
            if metadata.get("type") != "DocumentType":
                continue

            title = metadata.get("visibleName", uuid)
            bundle_path = self.xochitl_dir / uuid
            if not bundle_path.with_suffix(".content").exists():
                continue

            documents.append(
                RemarkableDocument(
                    uuid=uuid,
                    title=title,
                    safe_title=_safe_filename(title),
                    export_stem=f"{_safe_filename(title)}__{uuid[:8]}",
                    bundle_path=bundle_path,
                    folder_path_parts=self._folder_parts(metadata_by_id, metadata),
                    source_modified_ts=_normalize_timestamp(metadata.get("lastModified")),
                )
            )

        documents.sort(key=lambda doc: (doc.folder_path_parts, doc.title.casefold()))
        return documents

    def _load_metadata(self) -> dict[str, dict]:
        metadata_by_id: dict[str, dict] = {}
        for path in sorted(self.xochitl_dir.glob("*.metadata")):
            try:
                payload = json.loads(path.read_text())
            except json.JSONDecodeError:
                continue
            metadata_by_id[path.stem] = payload
        return metadata_by_id

    def _folder_parts(self, metadata_by_id: dict[str, dict], metadata: dict) -> list[str]:
        parts: list[str] = []
        parent_id = metadata.get("parent")
        while parent_id and parent_id in metadata_by_id:
            parent = metadata_by_id[parent_id]
            if parent.get("type") != "CollectionType" or parent.get("deleted"):
                break
            parts.append(_safe_filename(parent.get("visibleName", parent_id)))
            parent_id = parent.get("parent")
        parts.reverse()
        return parts


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value).strip()
    return cleaned or "untitled"


def _normalize_timestamp(value: object) -> int:
    if value is None:
        return 0

    parsed = int(str(value))
    if parsed > 10_000_000_000:
        return parsed // 1000
    return parsed

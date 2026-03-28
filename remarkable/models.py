from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class RemarkableDocument:
    uuid: str
    title: str
    safe_title: str
    export_stem: str
    bundle_path: Path
    folder_path_parts: list[str]
    source_modified_ts: int

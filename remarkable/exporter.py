from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from remarkable.repository import RemarkableRepository

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ExportResult:
    exported_count: int = 0
    skipped_count: int = 0
    failed_documents: list[str] | None = None

    def __post_init__(self) -> None:
        if self.failed_documents is None:
            self.failed_documents = []


class RemarkableExporter:
    def __init__(self, *, xochitl_dir: Path, export_dir: Path, rm2pdf_path: Path) -> None:
        self.xochitl_dir = xochitl_dir
        self.export_dir = export_dir
        self.rm2pdf_path = rm2pdf_path

    def export(self, *, fail_fast: bool = False) -> ExportResult:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        repository = RemarkableRepository(self.xochitl_dir)
        result = ExportResult()

        for document in repository.list_documents():
            output_dir = self.export_dir.joinpath(*document.folder_path_parts)
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / f"{document.export_stem}.pdf"
            manifest_path = output_path.with_suffix(".json")

            if not self._needs_export(document.bundle_path, output_path):
                if not manifest_path.exists():
                    self._write_manifest(manifest_path, document.uuid, document.title, document.source_modified_ts)
                result.skipped_count += 1
                continue

            try:
                subprocess.run(
                    [str(self.rm2pdf_path), str(document.bundle_path), str(output_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            except subprocess.CalledProcessError as exc:
                message = (
                    f"rm2pdf failed for {document.uuid} ({document.title}): "
                    f"{exc.stderr.strip() or exc.stdout.strip() or exc}"
                )
                if fail_fast:
                    raise RuntimeError(message) from exc
                logger.exception(message)
                result.failed_documents.append(document.uuid)
                continue
            self._write_manifest(manifest_path, document.uuid, document.title, document.source_modified_ts)
            result.exported_count += 1
            logger.info("Exported reMarkable document: %s", output_path)

        return result

    @staticmethod
    def _needs_export(bundle_path: Path, output_path: Path) -> bool:
        if not output_path.exists():
            return True
        source_mtime = max(
            path.stat().st_mtime
            for path in bundle_path.parent.glob(f"{bundle_path.name}*")
            if path.is_file()
        )
        return output_path.stat().st_mtime < source_mtime

    @staticmethod
    def _write_manifest(path: Path, source_uuid: str, title: str, source_modified_ts: int) -> None:
        path.write_text(
            json.dumps(
                {
                    "source_uuid": source_uuid,
                    "title": title,
                    "source_modified_ts": source_modified_ts,
                },
                indent=2,
            )
            + "\n"
        )

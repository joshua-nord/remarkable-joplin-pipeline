from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.remarkable.exceptions import ExportCommandError
from app.remarkable.metadata import RemarkableDocument, XochitlMetadataStore

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class DocumentExportPlan:
    document: RemarkableDocument
    output_path: Path
    source_signature: str
    exportable: bool
    skip_reason: str | None = None


@dataclass(slots=True)
class DocumentExportResult:
    uuid: str
    title: str
    output_path: Path
    status: str
    message: str | None = None


@dataclass(slots=True)
class ExportBatchSummary:
    total_documents: int = 0
    exportable_documents: int = 0
    ineligible_count: int = 0
    exported_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    results: list[DocumentExportResult] | None = None

    def __post_init__(self) -> None:
        if self.results is None:
            self.results = []


class ExportStateStore:
    def __init__(self, state_dir: Path) -> None:
        self.db_path = state_dir / "remarkable_exports.sqlite3"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exports (
                source_uuid TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source_signature TEXT NOT NULL,
                output_path TEXT NOT NULL,
                exported_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def matches(self, source_uuid: str, source_signature: str, output_path: Path) -> bool:
        row = self._conn.execute(
            "SELECT source_signature, output_path FROM exports WHERE source_uuid = ?",
            (source_uuid,),
        ).fetchone()
        return (
            row is not None
            and row["source_signature"] == source_signature
            and row["output_path"] == str(output_path)
            and output_path.exists()
        )

    def record_success(self, source_uuid: str, title: str, source_signature: str, output_path: Path) -> None:
        self._conn.execute(
            """
            INSERT INTO exports (source_uuid, title, source_signature, output_path, exported_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_uuid) DO UPDATE SET
                title = excluded.title,
                source_signature = excluded.source_signature,
                output_path = excluded.output_path,
                exported_at = excluded.exported_at
            """,
            (
                source_uuid,
                title,
                source_signature,
                str(output_path),
                datetime.now().astimezone().isoformat(),
            ),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()


class RM2PDFConverter:
    def __init__(self, rm2pdf_path: Path) -> None:
        self.rm2pdf_path = rm2pdf_path

    def convert(self, input_path: Path, output_path: Path) -> None:
        if not self.rm2pdf_path.exists():
            raise ExportCommandError(f"rm2pdf executable does not exist: {self.rm2pdf_path}")
        try:
            subprocess.run(
                [str(self.rm2pdf_path), str(input_path), str(output_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise ExportCommandError(
                f"rm2pdf failed for {input_path.name}: {exc.stderr.strip() or exc.stdout.strip() or exc}"
            ) from exc


class RemarkableLocalExporter:
    def __init__(
        self,
        *,
        metadata_store: XochitlMetadataStore,
        export_dir: Path,
        state_store: ExportStateStore,
        converter: RM2PDFConverter,
    ) -> None:
        self.metadata_store = metadata_store
        self.export_dir = export_dir
        self.state_store = state_store
        self.converter = converter

    def export_all(self) -> ExportBatchSummary:
        self.export_dir.mkdir(parents=True, exist_ok=True)
        documents = self.metadata_store.list_documents()
        plans = [self._build_plan(document) for document in documents]
        summary = ExportBatchSummary(
            total_documents=len(documents),
            exportable_documents=sum(1 for plan in plans if plan.exportable),
        )

        for plan in plans:
            if not plan.exportable:
                summary.ineligible_count += 1
                summary.results.append(
                    DocumentExportResult(
                        uuid=plan.document.uuid,
                        title=plan.document.title,
                        output_path=plan.output_path,
                        status="ineligible",
                        message=plan.skip_reason,
                    )
                )
                continue

            if plan.skip_reason == "unchanged":
                summary.skipped_count += 1
                summary.results.append(
                    DocumentExportResult(
                        uuid=plan.document.uuid,
                        title=plan.document.title,
                        output_path=plan.output_path,
                        status="skipped",
                        message="unchanged",
                    )
                )
                continue

            output_dir = plan.output_path.parent
            output_dir.mkdir(parents=True, exist_ok=True)
            try:
                logger.info("Exporting %s -> %s", plan.document.rm2pdf_input_path, plan.output_path)
                self.converter.convert(plan.document.rm2pdf_input_path, plan.output_path)
                self._write_manifest(plan.document, plan.output_path)
                self.state_store.record_success(
                    source_uuid=plan.document.uuid,
                    title=plan.document.title,
                    source_signature=plan.source_signature,
                    output_path=plan.output_path,
                )
                summary.exported_count += 1
                summary.results.append(
                    DocumentExportResult(
                        uuid=plan.document.uuid,
                        title=plan.document.title,
                        output_path=plan.output_path,
                        status="exported",
                    )
                )
            except ExportCommandError as exc:
                summary.failed_count += 1
                logger.error("Failed export for %s (%s): %s", plan.document.uuid, plan.document.title, exc)
                summary.results.append(
                    DocumentExportResult(
                        uuid=plan.document.uuid,
                        title=plan.document.title,
                        output_path=plan.output_path,
                        status="failed",
                        message=_short_error_message(str(exc)),
                    )
                )

        return summary

    def _build_plan(self, document: RemarkableDocument) -> DocumentExportPlan:
        output_path = self.export_dir.joinpath(*document.folder_path_parts) / f"{document.export_stem}.pdf"
        if not document.exportable:
            return DocumentExportPlan(
                document=document,
                output_path=output_path,
                source_signature="",
                exportable=False,
                skip_reason="document is missing .content or unsupported type",
            )

        source_signature = self._source_signature(document)
        if self.state_store.matches(document.uuid, source_signature, output_path):
            return DocumentExportPlan(
                document=document,
                output_path=output_path,
                source_signature=source_signature,
                exportable=True,
                skip_reason="unchanged",
            )

        return DocumentExportPlan(
            document=document,
            output_path=output_path,
            source_signature=source_signature,
            exportable=True,
        )

    @staticmethod
    def _source_signature(document: RemarkableDocument) -> str:
        digest = hashlib.sha256()
        for path in sorted(document.bundle_path.parent.glob(f"{document.bundle_path.name}*")):
            if not path.is_file():
                continue
            stat = path.stat()
            digest.update(path.name.encode("utf-8"))
            digest.update(str(stat.st_size).encode("utf-8"))
            digest.update(str(int(stat.st_mtime)).encode("utf-8"))
        return digest.hexdigest()

    @staticmethod
    def _write_manifest(document: RemarkableDocument, output_path: Path) -> None:
        output_path.with_suffix(".json").write_text(
            json.dumps(
                {
                    "source_uuid": document.uuid,
                    "title": document.title,
                    "source_modified_ts": document.last_modified_ts,
                    "exported_at": datetime.now().astimezone().isoformat(),
                    "folder_path": "/".join(document.folder_path_parts),
                    "document_type": document.document_type,
                    "file_type": document.file_type,
                    "source_pdf_present": document.source_pdf_path is not None,
                },
                indent=2,
            )
            + "\n"
        )


def format_export_summary(summary: ExportBatchSummary) -> str:
    lines = [
        f"Total documents found: {summary.total_documents}",
        f"Total exportable: {summary.exportable_documents}",
        f"Ineligible documents: {summary.ineligible_count}",
        f"Successfully exported: {summary.exported_count}",
        f"Skipped unchanged: {summary.skipped_count}",
        f"Failed exports: {summary.failed_count}",
        "",
        "Results:",
    ]
    for result in summary.results or []:
        line = f"  - {result.status.upper()} {result.uuid} | {result.title} | {result.output_path}"
        if result.message:
            line = f"{line} | {result.message}"
        lines.append(line)
    return "\n".join(lines)


def _short_error_message(message: str) -> str:
    return message.splitlines()[0].strip()

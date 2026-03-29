from __future__ import annotations

import argparse
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ExportArtifactEntry:
    source_uuid: str | None
    title: str | None
    exported_at: str | None
    source_modified_ts: int | None
    pdf_path: Path | None
    manifest_path: Path | None

    def sort_key(self) -> tuple[int, float, str, str]:
        exported_ts = _parse_timestamp(self.exported_at)
        mtime = 0.0
        path = self.pdf_path or self.manifest_path
        if path is not None and path.exists():
            mtime = path.stat().st_mtime
        source_uuid = self.source_uuid or ""
        path_key = str(path) if path is not None else ""
        return (int(exported_ts is not None), exported_ts or mtime, source_uuid, path_key)


@dataclass(slots=True)
class ExportDuplicateGroup:
    source_uuid: str
    title: str | None
    keep: ExportArtifactEntry
    stale: list[ExportArtifactEntry] = field(default_factory=list)


@dataclass(slots=True)
class ExportCleanupReport:
    total_groups: int = 0
    duplicate_groups: list[ExportDuplicateGroup] = field(default_factory=list)
    orphaned_pdfs: list[Path] = field(default_factory=list)
    orphaned_sidecars: list[Path] = field(default_factory=list)
    malformed_sidecars: list[tuple[Path, str]] = field(default_factory=list)
    unassociated_files: list[Path] = field(default_factory=list)

    @property
    def stale_file_count(self) -> int:
        count = len(self.orphaned_pdfs) + len(self.orphaned_sidecars)
        for group in self.duplicate_groups:
            for entry in group.stale:
                if entry.pdf_path is not None:
                    count += 1
                if entry.manifest_path is not None:
                    count += 1
        return count

    def stale_paths(self) -> list[Path]:
        paths: list[Path] = []
        for group in self.duplicate_groups:
            for entry in group.stale:
                if entry.pdf_path is not None:
                    paths.append(entry.pdf_path)
                if entry.manifest_path is not None:
                    paths.append(entry.manifest_path)
        paths.extend(self.orphaned_pdfs)
        paths.extend(self.orphaned_sidecars)
        return sorted(set(paths), key=str)


class ExportCleanupScanner:
    def __init__(self, export_dir: Path) -> None:
        self.export_dir = export_dir

    def scan(self) -> ExportCleanupReport:
        report = ExportCleanupReport()
        manifests_by_pdf: dict[Path, dict[str, object]] = {}
        invalid_manifest_pdfs: set[Path] = set()
        orphaned_sidecars: list[Path] = []
        malformed_sidecars: list[tuple[Path, str]] = []
        unassociated_files: list[Path] = []

        for path in sorted(self.export_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix == ".json":
                pdf_path = path.with_suffix(".pdf")
                if not pdf_path.exists():
                    orphaned_sidecars.append(path)
                    continue
                try:
                    payload = json.loads(path.read_text())
                except (OSError, json.JSONDecodeError) as exc:
                    invalid_manifest_pdfs.add(pdf_path)
                    malformed_sidecars.append((path, str(exc)))
                    continue
                manifests_by_pdf[pdf_path] = payload
                continue
            if path.suffix == ".pdf":
                continue
            unassociated_files.append(path)

        report.orphaned_sidecars = orphaned_sidecars
        report.malformed_sidecars = malformed_sidecars
        report.unassociated_files = unassociated_files

        grouped_entries: dict[str, list[ExportArtifactEntry]] = {}

        for pdf_path in sorted(self.export_dir.rglob("*.pdf")):
            payload = manifests_by_pdf.get(pdf_path)
            if payload is None:
                if pdf_path in invalid_manifest_pdfs:
                    continue
                report.orphaned_pdfs.append(pdf_path)
                continue

            source_uuid = _coerce_text(payload.get("source_uuid"))
            if source_uuid is None:
                invalid_manifest_pdfs.add(pdf_path)
                report.malformed_sidecars.append((pdf_path.with_suffix(".json"), "missing source_uuid"))
                continue

            entry = ExportArtifactEntry(
                source_uuid=source_uuid,
                title=_coerce_text(payload.get("title")),
                exported_at=_coerce_text(payload.get("exported_at")),
                source_modified_ts=_coerce_int(payload.get("source_modified_ts")),
                pdf_path=pdf_path,
                manifest_path=pdf_path.with_suffix(".json"),
            )
            grouped_entries.setdefault(source_uuid, []).append(entry)

        report.total_groups = len(grouped_entries)

        for source_uuid, entries in sorted(grouped_entries.items()):
            if len(entries) < 2:
                continue
            ordered = sorted(entries, key=lambda entry: entry.sort_key(), reverse=True)
            keep = ordered[0]
            title = next((entry.title for entry in ordered if entry.title), None)
            report.duplicate_groups.append(
                ExportDuplicateGroup(
                    source_uuid=source_uuid,
                    title=title,
                    keep=keep,
                    stale=ordered[1:],
                )
            )

        return report


def format_cleanup_report(report: ExportCleanupReport, *, dry_run: bool = True) -> str:
    lines = [
        f"Mode: {'dry-run' if dry_run else 'delete'}",
        f"Total export groups scanned: {report.total_groups}",
        f"Duplicate groups: {len(report.duplicate_groups)}",
        f"Orphaned PDFs: {len(report.orphaned_pdfs)}",
        f"Orphaned sidecars: {len(report.orphaned_sidecars)}",
        f"Malformed sidecars: {len(report.malformed_sidecars)}",
        f"Unassociated files: {len(report.unassociated_files)}",
        f"Total stale files {'that would be removed' if dry_run else 'removed'}: {report.stale_file_count}",
        "",
    ]

    if report.duplicate_groups:
        lines.append("Duplicate groups:")
        for group in report.duplicate_groups:
            lines.append(f"  - {group.source_uuid} | {group.title or '(unknown title)'}")
            lines.append(f"    keep: {_describe_entry(group.keep)}")
            for stale in group.stale:
                lines.append(f"    stale: {_describe_entry(stale)}")
        lines.append("")

    if report.orphaned_pdfs:
        lines.append("Orphaned PDFs:")
        for path in report.orphaned_pdfs:
            lines.append(f"  - {path}")
        lines.append("")

    if report.orphaned_sidecars:
        lines.append("Orphaned sidecars:")
        for path in report.orphaned_sidecars:
            lines.append(f"  - {path}")
        lines.append("")

    if report.malformed_sidecars:
        lines.append("Malformed sidecars:")
        for path, error in report.malformed_sidecars:
            lines.append(f"  - {path} | {error}")
        lines.append("")

    if report.unassociated_files:
        lines.append("Unassociated files:")
        for path in report.unassociated_files:
            lines.append(f"  - {path}")
        lines.append("")

    return "\n".join(lines).rstrip()


def remove_stale_exports(report: ExportCleanupReport) -> list[Path]:
    removed: list[Path] = []
    for path in report.stale_paths():
        try:
            path.unlink()
            logger.info("Removed stale export artifact: %s", path)
            removed.append(path)
        except FileNotFoundError:
            logger.info("Stale export artifact already absent: %s", path)
        except OSError as exc:
            logger.warning("Failed to remove stale export artifact %s: %s", path, exc)
    return removed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect or clean stale reMarkable exported PDFs and manifests.")
    parser.add_argument(
        "--export-dir",
        type=Path,
        default=Path(os.environ.get("EXPORT_DIR", "/data/exported")),
        help="Directory containing exported PDFs and sidecar manifests.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Explicitly request read-only reporting. This is the default behavior.",
    )
    parser.add_argument("--delete", action="store_true", help="Delete stale/orphaned export artifacts identified by the scanner.")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging.")
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    scanner = ExportCleanupScanner(args.export_dir)
    report = scanner.scan()

    if args.delete:
        remove_stale_exports(report)

    print(format_cleanup_report(report, dry_run=not args.delete))
    return 0


def _parse_timestamp(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


def _coerce_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _coerce_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _describe_entry(entry: ExportArtifactEntry) -> str:
    exported_at = entry.exported_at or "unknown-exported-at"
    pdf_path = entry.pdf_path or Path("(missing-pdf)")
    return f"{pdf_path} | exported_at={exported_at}"


if __name__ == "__main__":
    raise SystemExit(main())

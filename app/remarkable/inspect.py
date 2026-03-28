from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class FileEntry:
    name: str
    size_bytes: int


@dataclass(slots=True)
class XochitlInspectionSummary:
    root: Path
    metadata_files: list[FileEntry]
    content_files: list[FileEntry]
    pdf_files: list[FileEntry]

    @property
    def document_count(self) -> int:
        return len(self.metadata_files)


def inspect_xochitl(local_dir: Path) -> XochitlInspectionSummary:
    metadata_files: list[FileEntry] = []
    content_files: list[FileEntry] = []
    pdf_files: list[FileEntry] = []

    for path in sorted(p for p in local_dir.rglob("*") if p.is_file()):
        entry = FileEntry(
            name=str(path.relative_to(local_dir)),
            size_bytes=path.stat().st_size,
        )
        if path.suffix == ".metadata":
            metadata_files.append(entry)
        elif path.suffix == ".content":
            content_files.append(entry)
        elif path.suffix.lower() == ".pdf":
            pdf_files.append(entry)

    return XochitlInspectionSummary(
        root=local_dir,
        metadata_files=metadata_files,
        content_files=content_files,
        pdf_files=pdf_files,
    )


def format_summary(summary: XochitlInspectionSummary) -> str:
    lines = [
        f"Xochitl root: {summary.root}",
        f"Documents (.metadata): {len(summary.metadata_files)}",
        f"Content files (.content): {len(summary.content_files)}",
        f"PDF files (.pdf): {len(summary.pdf_files)}",
    ]

    for title, entries in (
        ("Metadata files", summary.metadata_files),
        ("Content files", summary.content_files),
        ("PDF files", summary.pdf_files),
    ):
        lines.append("")
        lines.append(f"{title}:")
        if not entries:
            lines.append("  (none)")
            continue
        for entry in entries:
            lines.append(f"  - {entry.name} ({entry.size_bytes} bytes)")

    return "\n".join(lines)

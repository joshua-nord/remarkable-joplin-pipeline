from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.remarkable.export import ExportStateStore, RemarkableLocalExporter
from app.remarkable.metadata import XochitlMetadataStore


class FakeConverter:
    def __init__(self) -> None:
        self.calls: list[tuple[Path, Path]] = []

    def convert(self, input_path: Path, output_path: Path) -> None:
        self.calls.append((input_path, output_path))
        output_path.write_bytes(b"%PDF-1.4")


class RemarkableExportTests(unittest.TestCase):
    def test_exporter_exports_once_and_skips_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xochitl_dir = root / "xochitl"
            export_dir = root / "exported"
            state_dir = root / "state"
            xochitl_dir.mkdir()

            (xochitl_dir / "doc.metadata").write_text(
                json.dumps(
                    {
                        "type": "DocumentType",
                        "visibleName": "Sprint Notes",
                        "parent": "",
                        "deleted": False,
                        "lastModified": "1711111111",
                    }
                )
            )
            (xochitl_dir / "doc.content").write_text(json.dumps({"fileType": "notebook"}))
            (xochitl_dir / "doc.pagedata").write_text("page")

            converter = FakeConverter()
            state_store = ExportStateStore(state_dir)
            exporter = RemarkableLocalExporter(
                metadata_store=XochitlMetadataStore(xochitl_dir),
                export_dir=export_dir,
                state_store=state_store,
                converter=converter,
            )

            first = exporter.export_all()
            second = exporter.export_all()
            state_store.close()

            self.assertEqual(first.exported_count, 1)
            self.assertEqual(first.skipped_count, 0)
            self.assertEqual(second.exported_count, 0)
            self.assertEqual(second.skipped_count, 1)
            self.assertEqual(len(converter.calls), 1)
            self.assertTrue(any(path.suffix == ".json" for path in export_dir.iterdir()))

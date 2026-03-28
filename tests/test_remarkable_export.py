from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.remarkable.export import ExportStateStore, HybridRemarkableConverter, RM2PDFConverter, RMRLPDFConverter, RemarkableLocalExporter
from app.remarkable.metadata import XochitlMetadataStore


class FakeConverter:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Path]] = []

    def convert(self, document, output_path: Path) -> str:
        self.calls.append((document.uuid, output_path))
        output_path.write_bytes(b"%PDF-1.4")
        return "fake"

    def engine_for(self, document) -> str:
        return "fake"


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

    def test_rm2pdf_converter_uses_pdf_file_for_pdf_backed_documents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xochitl_dir = root / "xochitl"
            xochitl_dir.mkdir()

            metadata_path = xochitl_dir / "doc.metadata"
            content_path = xochitl_dir / "doc.content"
            pdf_path = xochitl_dir / "doc.pdf"
            metadata_path.write_text(
                json.dumps(
                    {
                        "type": "DocumentType",
                        "visibleName": "Annotated PDF",
                        "parent": "",
                        "deleted": False,
                        "lastModified": "1711111111",
                    }
                )
            )
            content_path.write_text(json.dumps({"fileType": "pdf"}))
            pdf_path.write_bytes(b"%PDF-1.4")

            document = XochitlMetadataStore(xochitl_dir).list_documents()[0]
            self.assertEqual(document.file_type, "pdf")

            rm2pdf_path = root / "rm2pdf"
            rm2pdf_path.write_text("#!/bin/sh\n")
            output_path = root / "out.pdf"
            converter = RM2PDFConverter(rm2pdf_path=rm2pdf_path)

            with patch("app.remarkable.export.subprocess.run") as run_mock:
                converter.convert(document, output_path)

            run_mock.assert_called_once()
            command = run_mock.call_args.args[0]
            self.assertEqual(command[0], str(rm2pdf_path))
            self.assertEqual(command[1], str(pdf_path))
            self.assertEqual(command[2], str(output_path))

    def test_exporter_removes_superseded_output_when_export_path_changes(self) -> None:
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
                        "visibleName": "Quick sheets",
                        "parent": "",
                        "deleted": False,
                        "lastModified": "1711111111",
                    }
                )
            )
            (xochitl_dir / "doc.content").write_text(json.dumps({"fileType": "notebook"}))
            (xochitl_dir / "doc.pagedata").write_text("page")

            old_output = export_dir / "2024-01-01_00-00__Quick sheets__doc.pdf"
            old_output.parent.mkdir(parents=True, exist_ok=True)
            old_output.write_bytes(b"old-pdf")
            old_output.with_suffix(".json").write_text("{}")

            converter = FakeConverter()
            state_store = ExportStateStore(state_dir)
            state_store.record_success(
                source_uuid="doc",
                title="Quick sheets",
                source_signature="old-signature",
                output_path=old_output,
            )

            exporter = RemarkableLocalExporter(
                metadata_store=XochitlMetadataStore(xochitl_dir),
                export_dir=export_dir,
                state_store=state_store,
                converter=converter,
            )

            summary = exporter.export_all()
            state_store.close()

            new_output = export_dir / "2024-03-22_08-38__Quick sheets__doc.pdf"
            self.assertEqual(summary.exported_count, 1)
            self.assertFalse(old_output.exists())
            self.assertFalse(old_output.with_suffix(".json").exists())
            self.assertTrue(new_output.exists())
            self.assertTrue(new_output.with_suffix(".json").exists())

    def test_rmrl_converter_uses_no_expand_for_pdf_backed_documents(self) -> None:
        converter = RMRLPDFConverter(Path("/tmp/python"), no_expand=True)
        document = type(
            "Doc",
            (),
            {
                "uuid": "uuid-1",
                "source_pdf_path": Path("/tmp/source.pdf"),
                "metadata_path": Path("/tmp/source.metadata"),
            },
        )()

        with patch("app.remarkable.export.subprocess.run") as run_mock, patch.object(Path, "exists", return_value=True):
            converter.convert(document, Path("/tmp/output.pdf"))

        command = run_mock.call_args.args[0]
        self.assertEqual(
            command,
            ["/tmp/python", "-m", "rmrl", "--no-expand", "/tmp/source.pdf", "/tmp/output.pdf"],
        )

    def test_rmrl_converter_adds_pythonpath_when_source_path_is_configured(self) -> None:
        converter = RMRLPDFConverter(Path("/tmp/python"), source_path=Path("/tmp/rmrl-src"), no_expand=True)
        document = type(
            "Doc",
            (),
            {
                "uuid": "uuid-1",
                "source_pdf_path": Path("/tmp/source.pdf"),
                "metadata_path": Path("/tmp/source.metadata"),
            },
        )()

        with patch("app.remarkable.export.subprocess.run") as run_mock, patch.object(Path, "exists", return_value=True):
            converter.convert(document, Path("/tmp/output.pdf"))

        kwargs = run_mock.call_args.kwargs
        self.assertIn("env", kwargs)
        self.assertEqual(kwargs["env"]["PYTHONPATH"], "/tmp/rmrl-src")

    def test_hybrid_converter_prefers_rmrl_for_pdf_backed_documents_when_configured(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            converter = HybridRemarkableConverter(
                rm2pdf_path=root / "rm2pdf",
                rmrl_python_path=root / "python",
                rmrl_source_path=root / "rmrl-src",
                rmrl_no_expand=True,
            )
            document = type("Doc", (), {"file_type": "pdf"})()
            self.assertEqual(converter.engine_for(document), "rmrl-no-expand")

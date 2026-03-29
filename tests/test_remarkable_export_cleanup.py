from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.remarkable.export_cleanup import ExportCleanupScanner, format_cleanup_report, remove_stale_exports


class RemarkableExportCleanupTests(unittest.TestCase):
    def test_scanner_identifies_duplicate_exports_and_orphans(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            export_dir = Path(tmp)

            current_pdf = export_dir / "2026-03-28_22-45__Quick sheets__a7bb1d15.pdf"
            current_pdf.write_bytes(b"new")
            current_pdf.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "source_uuid": "a7bb1d15-b7af-4f8c-880c-1bad12b3256a",
                        "title": "Quick sheets",
                        "exported_at": "2026-03-28T22:45:00-04:00",
                    }
                )
            )

            old_pdf = export_dir / "2023-10-26_13-31__Quick sheets__a7bb1d15.pdf"
            old_pdf.write_bytes(b"old")
            old_pdf.with_suffix(".json").write_text(
                json.dumps(
                    {
                        "source_uuid": "a7bb1d15-b7af-4f8c-880c-1bad12b3256a",
                        "title": "Quick sheets",
                        "exported_at": "2023-10-26T13:31:00-04:00",
                    }
                )
            )

            orphan_pdf = export_dir / "orphan.pdf"
            orphan_pdf.write_bytes(b"orphan")

            orphan_sidecar = export_dir / "lonely.json"
            orphan_sidecar.write_text("{}")

            malformed_pdf = export_dir / "broken.pdf"
            malformed_pdf.write_bytes(b"broken")
            malformed_pdf.with_suffix(".json").write_text("{ not json")

            scanner = ExportCleanupScanner(export_dir)
            report = scanner.scan()

            self.assertEqual(report.total_groups, 1)
            self.assertEqual(len(report.duplicate_groups), 1)
            duplicate = report.duplicate_groups[0]
            self.assertEqual(duplicate.source_uuid, "a7bb1d15-b7af-4f8c-880c-1bad12b3256a")
            self.assertEqual(duplicate.keep.pdf_path, current_pdf)
            self.assertEqual([entry.pdf_path for entry in duplicate.stale], [old_pdf])
            self.assertEqual(report.orphaned_pdfs, [orphan_pdf])
            self.assertEqual(report.orphaned_sidecars, [orphan_sidecar])
            self.assertEqual(len(report.malformed_sidecars), 1)
            self.assertEqual(report.malformed_sidecars[0][0], malformed_pdf.with_suffix(".json"))
            self.assertEqual(report.stale_file_count, 4)

    def test_delete_removes_duplicate_and_orphan_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            export_dir = Path(tmp)

            keep_pdf = export_dir / "new.pdf"
            keep_pdf.write_bytes(b"new")
            keep_pdf.with_suffix(".json").write_text(
                json.dumps({"source_uuid": "uuid-1", "title": "Doc", "exported_at": "2026-03-28T10:00:00-04:00"})
            )

            stale_pdf = export_dir / "old.pdf"
            stale_pdf.write_bytes(b"old")
            stale_pdf.with_suffix(".json").write_text(
                json.dumps({"source_uuid": "uuid-1", "title": "Doc", "exported_at": "2026-03-27T10:00:00-04:00"})
            )

            orphan_sidecar = export_dir / "orphan.json"
            orphan_sidecar.write_text("{}")

            report = ExportCleanupScanner(export_dir).scan()
            removed = remove_stale_exports(report)

            self.assertEqual(set(removed), {stale_pdf, stale_pdf.with_suffix(".json"), orphan_sidecar})
            self.assertTrue(keep_pdf.exists())
            self.assertTrue(keep_pdf.with_suffix(".json").exists())
            self.assertFalse(stale_pdf.exists())
            self.assertFalse(stale_pdf.with_suffix(".json").exists())
            self.assertFalse(orphan_sidecar.exists())

    def test_format_report_includes_summary_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            export_dir = Path(tmp)
            pdf_path = export_dir / "doc.pdf"
            pdf_path.write_bytes(b"pdf")
            pdf_path.with_suffix(".json").write_text(
                json.dumps({"source_uuid": "uuid-1", "title": "Doc", "exported_at": "2026-03-28T10:00:00-04:00"})
            )

            report = ExportCleanupScanner(export_dir).scan()
            text = format_cleanup_report(report, dry_run=True)

            self.assertIn("Mode: dry-run", text)
            self.assertIn("Total export groups scanned: 1", text)
            self.assertIn("Duplicate groups: 0", text)
            self.assertIn("Total stale files that would be removed: 0", text)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.remarkable.inspect import format_summary, inspect_xochitl


class RemarkableInspectTests(unittest.TestCase):
    def test_inspect_xochitl_groups_expected_file_types(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "doc.metadata").write_text("{}")
            (root / "doc.content").write_text("{}")
            (root / "doc.pdf").write_bytes(b"%PDF-1.4")

            summary = inspect_xochitl(root)

            self.assertEqual(len(summary.metadata_files), 1)
            self.assertEqual(len(summary.content_files), 1)
            self.assertEqual(len(summary.pdf_files), 1)
            self.assertIn("Documents (.metadata): 1", format_summary(summary))

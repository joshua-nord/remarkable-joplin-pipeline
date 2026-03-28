from __future__ import annotations

import unittest

from app.pipeline import build_parser


class PipelineCliTests(unittest.TestCase):
    def test_process_only_flag_is_supported(self) -> None:
        args = build_parser().parse_args(["--process-only"])
        self.assertTrue(args.process_only)
        self.assertFalse(args.sync_only)
        self.assertFalse(args.export_only)
        self.assertFalse(args.import_only)

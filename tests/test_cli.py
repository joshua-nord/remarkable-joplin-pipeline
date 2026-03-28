from __future__ import annotations

import unittest

from app.pipeline import build_parser


class CliTests(unittest.TestCase):
    def test_parser_defaults(self) -> None:
        args = build_parser().parse_args([])
        self.assertFalse(args.sync_only)
        self.assertFalse(args.export_only)
        self.assertFalse(args.import_only)
        self.assertFalse(args.process_only)
        self.assertFalse(args.skip_verify)
        self.assertFalse(args.verbose)

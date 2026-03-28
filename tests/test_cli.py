from __future__ import annotations

import unittest

from importer.cli import build_parser


class CliTests(unittest.TestCase):
    def test_parser_defaults(self) -> None:
        args = build_parser().parse_args([])
        self.assertFalse(args.skip_sync)
        self.assertFalse(args.skip_export)
        self.assertFalse(args.skip_import)
        self.assertFalse(args.fail_fast_export)
        self.assertFalse(args.verbose)

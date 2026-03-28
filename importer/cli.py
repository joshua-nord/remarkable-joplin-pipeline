from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remarkable-joplin-pipeline",
        description="Mirror reMarkable notes, export PDFs, and import them into Joplin.",
    )
    parser.add_argument("--skip-sync", action="store_true", help="Skip mirroring xochitl data from the tablet.")
    parser.add_argument("--skip-export", action="store_true", help="Skip PDF export from mirrored xochitl data.")
    parser.add_argument("--skip-import", action="store_true", help="Skip import into Joplin.")
    parser.add_argument(
        "--fail-fast-export",
        action="store_true",
        help="Stop immediately if an individual reMarkable export fails.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser

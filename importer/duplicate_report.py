from __future__ import annotations

import argparse
from collections import defaultdict
from typing import Any

from importer.config import load_settings
from importer.logging import configure_logging
from importer.service import PdfImporter
from joplin.client import JoplinClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remarkable-joplin-duplicates",
        description="Report duplicate Joplin notes grouped by reMarkable Source UUID.",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    configure_logging(verbose=args.verbose)
    settings = load_settings()
    client = JoplinClient(base_url=settings.joplin_api_url, token=settings.joplin_token)
    notebook_id = client.get_notebook_id(settings.joplin_notebook_name)
    if notebook_id is None:
        print(f"Notebook not found: {settings.joplin_notebook_name}")
        return 0

    duplicates = find_duplicate_notes_by_source_uuid(client.list_notes(parent_id=notebook_id))
    if not duplicates:
        print(f"No duplicate Source UUID groups found in notebook {settings.joplin_notebook_name}.")
        return 0

    print(f"Duplicate Source UUID groups in notebook {settings.joplin_notebook_name}: {len(duplicates)}")
    for source_uuid, notes in sorted(duplicates.items()):
        preferred = min(notes, key=PdfImporter._recovery_sort_key)
        print(f"\nSource UUID: {source_uuid} ({len(notes)} notes)")
        print(f"Preferred recovery note: {preferred['id']}")
        for note in sorted(notes, key=PdfImporter._recovery_sort_key):
            created = PdfImporter._note_timestamp_value(note, "user_created_time", "created_time")
            updated = PdfImporter._note_timestamp_value(note, "user_updated_time", "updated_time")
            print(
                f"  - id={note['id']} created={created} updated={updated} title={note.get('title', '')}"
            )
    return 0


def find_duplicate_notes_by_source_uuid(notes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for note in notes:
        source_uuid = PdfImporter._source_uuid_from_note_body(note.get("body", ""))
        if source_uuid:
            grouped[source_uuid].append(note)
    return {
        source_uuid: grouped_notes
        for source_uuid, grouped_notes in grouped.items()
        if len(grouped_notes) > 1
    }


if __name__ == "__main__":
    raise SystemExit(main())

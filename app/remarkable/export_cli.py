from __future__ import annotations

import argparse
import logging

from importer.logging import configure_logging

from app.remarkable.config import load_export_settings
from app.remarkable.exceptions import ExportCommandError, RemarkableConfigurationError
from app.remarkable.export import (
    ExportStateStore,
    HybridRemarkableConverter,
    RemarkableLocalExporter,
    format_export_summary,
)
from app.remarkable.metadata import XochitlMetadataStore

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remarkable-local-export",
        description="Export PDFs from a local mirrored reMarkable xochitl directory.",
    )
    parser.add_argument("--plan-only", action="store_true", help="Print discovery and export planning without exporting.")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    configure_logging(verbose=args.verbose)

    try:
        settings = load_export_settings(require_rm2pdf=not args.plan_only)
        metadata_store = XochitlMetadataStore(settings.xochitl_dir)

        if args.plan_only:
            documents = metadata_store.list_documents()
            exportable = sum(1 for document in documents if document.exportable)
            print(f"Total documents found: {len(documents)}")
            print(f"Total exportable: {exportable}")
            for document in documents:
                output_path = settings.export_dir.joinpath(*document.folder_path_parts) / f"{document.export_stem}.pdf"
                print(
                    f"  - {document.uuid} | {document.title} | exportable={document.exportable} | "
                    f"file_type={document.file_type or 'unknown'} | output={output_path}"
                )
            return 0

        state_store = ExportStateStore(settings.state_dir)
        try:
            exporter = RemarkableLocalExporter(
                metadata_store=metadata_store,
                export_dir=settings.export_dir,
                state_store=state_store,
                converter=HybridRemarkableConverter(
                    rm2pdf_path=settings.rm2pdf_path,
                    rmrl_python_path=settings.rmrl_python_path,
                    rmrl_source_path=settings.rmrl_source_path,
                    rmrl_no_expand=settings.rmrl_no_expand,
                ),
            )
            summary = exporter.export_all()
        finally:
            state_store.close()

        print(format_export_summary(summary))
        return 0
    except RemarkableConfigurationError as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except ExportCommandError as exc:
        logger.error("Export failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

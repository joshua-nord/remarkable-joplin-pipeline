from __future__ import annotations

import logging
from argparse import Namespace

import requests

from importer.cli import build_parser
from importer.config import load_settings
from importer.exceptions import JoplinApiError, PipelineConfigurationError
from importer.logging import configure_logging
from importer.models import PipelineResult
from importer.service import PdfImporter
from importer.state import ImportStateStore
from joplin.client import JoplinClient
from remarkable.exporter import RemarkableExporter
from remarkable.sync import RemarkableSyncClient

logger = logging.getLogger(__name__)


def run(args: Namespace) -> PipelineResult:
    settings = load_settings()
    state_store = ImportStateStore(settings.state_db_path)
    result = PipelineResult()
    try:
        if not args.skip_sync and settings.remarkable_host and settings.remarkable_ssh_key_path:
            sync_client = RemarkableSyncClient(
                host=settings.remarkable_host,
                ssh_key_path=settings.remarkable_ssh_key_path,
                remote_dir=settings.remarkable_remote_dir,
            )
            sync_client.mirror_to(settings.xochitl_dir)
            result.synced = True
            logger.info("Mirrored reMarkable xochitl data into %s", settings.xochitl_dir)

        if not args.skip_export and settings.rm2pdf_path and settings.xochitl_dir.exists():
            exporter = RemarkableExporter(
                xochitl_dir=settings.xochitl_dir,
                export_dir=settings.pdf_scan_dir,
                rm2pdf_path=settings.rm2pdf_path,
            )
            export_result = exporter.export(fail_fast=args.fail_fast_export)
            result.exported_count = export_result.exported_count
            result.export_failures = len(export_result.failed_documents or [])
            logger.info(
                "Export step complete: exported=%s skipped=%s failed=%s",
                export_result.exported_count,
                export_result.skipped_count,
                result.export_failures,
            )

        if not args.skip_import:
            joplin_client = JoplinClient(
                base_url=settings.joplin_api_url,
                token=settings.joplin_token,
            )
            importer = PdfImporter(
                pdf_dir=settings.pdf_scan_dir,
                state_store=state_store,
                joplin_client=joplin_client,
                notebook_name=settings.joplin_notebook_name,
            )
            import_result = importer.run()
            result.imported_count = import_result.imported_count
            result.skipped_count = import_result.skipped_count
            logger.info(
                "Import step complete: imported=%s skipped=%s notebook=%s",
                import_result.imported_count,
                import_result.skipped_count,
                settings.joplin_notebook_name,
            )
    finally:
        state_store.close()

    return result


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(verbose=args.verbose)
    try:
        result = run(args)
    except PipelineConfigurationError as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except JoplinApiError as exc:
        logger.error("Joplin API request failed: %s", exc)
        return 1
    except requests.RequestException as exc:
        logger.error("Unexpected requests error: %s", exc)
        return 1
    except RuntimeError as exc:
        logger.error("Pipeline failed: %s", exc)
        return 1

    logger.info(
        "Pipeline finished: synced=%s exported=%s export_failures=%s imported=%s skipped=%s",
        result.synced,
        result.exported_count,
        result.export_failures,
        result.imported_count,
        result.skipped_count,
    )
    return 0

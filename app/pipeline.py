from __future__ import annotations

import argparse
import logging

from importer.config import load_settings as load_import_settings
from importer.exceptions import JoplinApiError, PipelineConfigurationError
from importer.logging import configure_logging
from importer.models import PipelineResult
from importer.service import PdfImporter
from importer.state import ImportStateStore
from joplin.client import JoplinClient

from app.remarkable.config import load_export_settings, load_sync_settings
from app.remarkable.exceptions import ExportCommandError, RemarkableConfigurationError, SSHCommandError, SyncCommandError
from app.remarkable.export import ExportStateStore, HybridRemarkableConverter, RemarkableLocalExporter
from app.remarkable.metadata import XochitlMetadataStore
from app.remarkable.ssh_client import SSHClient
from app.remarkable.sync import XochitlSyncer

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remarkable-joplin-pipeline",
        description="Run sync, export, and import stages for the reMarkable -> Joplin pipeline.",
    )
    stage_group = parser.add_mutually_exclusive_group()
    stage_group.add_argument("--sync-only", action="store_true", help="Run only the tablet sync stage.")
    stage_group.add_argument("--export-only", action="store_true", help="Run only the local export stage.")
    stage_group.add_argument("--import-only", action="store_true", help="Run only the Joplin import stage.")
    stage_group.add_argument(
        "--process-only",
        action="store_true",
        help="Run export and import only, without attempting tablet sync.",
    )
    parser.add_argument("--skip-verify", action="store_true", help="Skip the sync SSH verification step.")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    configure_logging(verbose=args.verbose)
    result = PipelineResult()

    try:
        process_only = args.process_only
        run_sync = args.sync_only or (not args.export_only and not args.import_only and not process_only)
        run_export = args.export_only or process_only or (not args.sync_only and not args.import_only)
        run_import = args.import_only or process_only or (not args.sync_only and not args.export_only)

        if run_sync:
            result = _run_sync(result, skip_verify=args.skip_verify)
        if run_export:
            result = _run_export(result)
        if run_import:
            result = _run_import(result)
    except (PipelineConfigurationError, RemarkableConfigurationError) as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except (SSHCommandError, SyncCommandError, ExportCommandError, JoplinApiError) as exc:
        logger.error("Pipeline failed: %s", exc)
        return 1

    logger.info(
        "Pipeline summary: mode=%s sync_ok=%s sync_skipped=%s sync_failed=%s discovered=%s exported=%s export_skipped=%s export_failed=%s imported=%s import_skipped=%s import_failed=%s",
        _mode_name(args),
        result.synced,
        result.sync_skipped,
        result.sync_failed,
        result.discovered_documents,
        result.exported_count,
        result.export_skipped_count,
        result.export_failures,
        result.imported_count,
        result.import_skipped_count,
        result.import_failed_count,
    )
    if args.sync_only and not result.synced and not result.sync_skipped:
        return 1
    if not args.process_only and (result.export_failures > 0 or result.import_failed_count > 0):
        return 1
    return 0


def _run_sync(result: PipelineResult, *, skip_verify: bool) -> PipelineResult:
    settings = load_sync_settings()
    ssh_client = SSHClient(
        host=settings.host,
        identity_file=settings.ssh_key_path,
        user=settings.ssh_user,
        port=settings.ssh_port,
        connect_timeout=settings.ssh_connect_timeout,
    )
    syncer = XochitlSyncer(
        ssh_client=ssh_client,
        remote_dir=settings.remote_dir,
        local_dir=settings.local_dir,
    )
    sync_result = syncer.sync_or_skip(skip_verify=skip_verify)
    result.synced = not sync_result.skipped
    result.sync_skipped = sync_result.skipped
    result.sync_failed = False
    if sync_result.skipped:
        logger.warning("Skipping sync because the tablet is offline: %s", sync_result.skip_reason)
    return result


def _run_export(result: PipelineResult) -> PipelineResult:
    settings = load_export_settings()
    metadata_store = XochitlMetadataStore(settings.xochitl_dir)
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

    result.discovered_documents = summary.total_documents
    result.exported_count = summary.exported_count
    result.export_skipped_count = summary.skipped_count
    result.export_failures = summary.failed_count
    logger.info(
        "Export stage complete: discovered=%s exported=%s skipped=%s failed=%s",
        summary.total_documents,
        summary.exported_count,
        summary.skipped_count,
        summary.failed_count,
    )
    return result


def _run_import(result: PipelineResult) -> PipelineResult:
    settings = load_import_settings()
    state_store = ImportStateStore(settings.state_db_path)
    try:
        client = JoplinClient(base_url=settings.joplin_api_url, token=settings.joplin_token)
        importer = PdfImporter(
            pdf_dir=settings.export_dir,
            state_store=state_store,
            joplin_client=client,
            notebook_name=settings.joplin_notebook_name,
        )
        import_result = importer.run()
    finally:
        state_store.close()

    result.imported_count = import_result.imported_count
    result.import_skipped_count = import_result.skipped_count
    result.import_failed_count = import_result.failed_count
    logger.info(
        "Import stage complete: imported=%s skipped=%s failed=%s",
        import_result.imported_count,
        import_result.skipped_count,
        import_result.failed_count,
    )
    return result


def _mode_name(args: argparse.Namespace) -> str:
    if args.sync_only:
        return "sync-only"
    if args.export_only:
        return "export-only"
    if args.import_only:
        return "import-only"
    if args.process_only:
        return "process-only"
    return "full"

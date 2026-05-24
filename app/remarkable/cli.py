from __future__ import annotations

import argparse
import logging

from importer.logging import configure_logging

from app.remarkable.config import load_settings
from app.remarkable.exceptions import RemarkableConfigurationError, SSHCommandError, SyncCommandError
from app.remarkable.inspect import format_summary, inspect_xochitl
from app.remarkable.ssh_client import SSHClient
from app.remarkable.sync import XochitlSyncer

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remarkable-source-sync",
        description="Sync reMarkable xochitl data locally and print a summary.",
    )
    parser.add_argument("--skip-verify", action="store_true", help="Skip the initial SSH connectivity check.")
    parser.add_argument("--summary-only", action="store_true", help="Only inspect the local xochitl directory.")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    configure_logging(verbose=args.verbose)

    try:
        settings = load_settings()
        if args.summary_only:
            summary = inspect_xochitl(settings.local_dir)
            print(format_summary(summary))
            return 0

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

        sync_result = syncer.sync_or_skip(skip_verify=args.skip_verify)
        if sync_result.skipped:
            logger.warning("Skipping sync because the tablet is offline: %s", sync_result.skip_reason)
        summary = inspect_xochitl(settings.local_dir)
        print(format_summary(summary))
        return 0
    except RemarkableConfigurationError as exc:
        logger.error("Configuration error: %s", exc)
        return 2
    except SSHCommandError as exc:
        logger.error("SSH verification failed: %s", exc)
        return 1
    except SyncCommandError as exc:
        logger.error("Sync failed: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

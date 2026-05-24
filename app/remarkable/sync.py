from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.remarkable.exceptions import SSHCommandError, SyncCommandError
from app.remarkable.ssh_client import SSHClient

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SyncResult:
    local_dir: Path
    file_count: int
    total_bytes: int
    skipped: bool = False
    skip_reason: str | None = None


class XochitlSyncer:
    def __init__(
        self,
        *,
        ssh_client: SSHClient,
        remote_dir: str,
        local_dir: Path,
    ) -> None:
        self.ssh_client = ssh_client
        self.remote_dir = remote_dir.rstrip("/")
        self.local_dir = local_dir

    def verify_connection(self) -> None:
        logger.info("Verifying SSH connectivity to reMarkable host %s", self.ssh_client.host)
        self.ssh_client.run("uname -a && test -d \"$HOME/.local/share/remarkable/xochitl\"")

    def sync_or_skip(self, *, skip_verify: bool = False) -> SyncResult:
        try:
            if not skip_verify:
                self.verify_connection()
            return self.sync()
        except (SSHCommandError, SyncCommandError) as exc:
            if not is_unavailable_error(exc):
                raise
            reason = str(exc).strip() or "reMarkable host is unavailable"
            return SyncResult(
                local_dir=self.local_dir,
                file_count=0,
                total_bytes=0,
                skipped=True,
                skip_reason=reason,
            )

    def sync(self) -> SyncResult:
        try:
            self.local_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SyncCommandError(f"Unable to prepare local xochitl directory {self.local_dir}: {exc}") from exc
        remote_source = f"{self.ssh_client.user}@{self.ssh_client.host}:{self.remote_dir}/"
        rsync_command = [
            "rsync",
            "-az",
            "--delete",
            "-e",
            self._rsync_ssh_command(),
            remote_source,
            f"{self.local_dir}/",
        ]
        logger.info("Syncing xochitl from %s to %s", remote_source, self.local_dir)
        logger.debug("rsync exec: %s", rsync_command)
        try:
            subprocess.run(
                rsync_command,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise SyncCommandError(
                f"rsync failed: {exc.stderr.strip() or exc.stdout.strip() or exc}"
            ) from exc

        file_count, total_bytes = self._summarize_local_dir()
        logger.info("Sync complete: files=%s bytes=%s dir=%s", file_count, total_bytes, self.local_dir)
        return SyncResult(
            local_dir=self.local_dir,
            file_count=file_count,
            total_bytes=total_bytes,
        )

    def _rsync_ssh_command(self) -> str:
        return " ".join(
            [
                "ssh",
                "-i",
                str(self.ssh_client.identity_file),
                "-p",
                str(self.ssh_client.port),
                "-o",
                f"ConnectTimeout={self.ssh_client.connect_timeout}",
                "-o",
                "BatchMode=yes",
                "-o",
                "StrictHostKeyChecking=accept-new",
                "-o",
                "HostKeyAlgorithms=+ssh-rsa",
                "-o",
                "PubkeyAcceptedAlgorithms=+ssh-rsa",
            ]
        )

    def _summarize_local_dir(self) -> tuple[int, int]:
        file_count = 0
        total_bytes = 0
        for path in self.local_dir.rglob("*"):
            if not path.is_file():
                continue
            file_count += 1
            total_bytes += path.stat().st_size
        return file_count, total_bytes


def is_unavailable_error(exc: BaseException) -> bool:
    message = str(exc).lower()
    if not message:
        return False
    transient_markers = (
        "connection timed out",
        "connection refused",
        "no route to host",
        "network is unreachable",
        "could not resolve hostname",
        "name or service not known",
        "connection closed",
        "broken pipe",
    )
    return any(marker in message for marker in transient_markers)

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path

from app.remarkable.exceptions import SSHCommandError

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class SSHClient:
    host: str
    identity_file: Path
    user: str = "root"
    port: int = 22
    connect_timeout: int = 10

    def run(self, command: str) -> subprocess.CompletedProcess[str]:
        ssh_command = self.base_command() + [command]
        logger.info("Running SSH command on %s@%s:%s", self.user, self.host, self.port)
        logger.debug("SSH exec: %s", ssh_command)
        try:
            return subprocess.run(
                ssh_command,
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise SSHCommandError(
                f"SSH command failed: {exc.stderr.strip() or exc.stdout.strip() or exc}"
            ) from exc

    def base_command(self) -> list[str]:
        return [
            "ssh",
            "-i",
            str(self.identity_file),
            "-p",
            str(self.port),
            "-o",
            f"ConnectTimeout={self.connect_timeout}",
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=accept-new",
            "-o",
            "HostKeyAlgorithms=+ssh-rsa",
            "-o",
            "PubkeyAcceptedAlgorithms=+ssh-rsa",
            f"{self.user}@{self.host}",
        ]

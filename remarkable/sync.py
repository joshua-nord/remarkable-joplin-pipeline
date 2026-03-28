from __future__ import annotations

import subprocess
from pathlib import Path


class RemarkableSyncClient:
    def __init__(
        self,
        *,
        host: str,
        ssh_key_path: Path,
        remote_dir: str = "/home/root/.local/share/remarkable/xochitl",
    ) -> None:
        self.host = host
        self.ssh_key_path = ssh_key_path
        self.remote_dir = remote_dir

    def mirror_to(self, destination: Path) -> None:
        destination.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                [
                    "rsync",
                    "-az",
                    "--delete",
                    "-e",
                    f"ssh -i {self.ssh_key_path} -o StrictHostKeyChecking=accept-new",
                    f"root@{self.host}:{self.remote_dir}/",
                    f"{destination}/",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"reMarkable rsync failed: {exc.stderr.strip() or exc.stdout.strip() or exc}"
            ) from exc

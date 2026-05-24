from __future__ import annotations

import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from app.remarkable.exceptions import SSHCommandError
from app.remarkable.sync import XochitlSyncer


class FakeSSHClient:
    def __init__(self) -> None:
        self.host = "10.0.0.50"
        self.user = "root"
        self.identity_file = Path("/tmp/key")
        self.port = 22
        self.connect_timeout = 10
        self.commands: list[str] = []

    def run(self, command: str) -> None:
        self.commands.append(command)


class RemarkableSyncTests(unittest.TestCase):
    def test_syncer_summarizes_existing_local_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp)
            (local_dir / "doc.metadata").write_text("{}")
            (local_dir / "doc.content").write_text("{}")

            syncer = XochitlSyncer(
                ssh_client=FakeSSHClient(),
                remote_dir="/home/root/.local/share/remarkable/xochitl",
                local_dir=local_dir,
            )

            file_count, total_bytes = syncer._summarize_local_dir()

            self.assertEqual(file_count, 2)
            self.assertGreater(total_bytes, 0)

    def test_sync_or_skip_skips_when_ssh_verification_says_host_is_unavailable(self) -> None:
        class OfflineSSHClient(FakeSSHClient):
            def run(self, command: str) -> None:
                raise SSHCommandError("Connection timed out")

        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp)
            syncer = XochitlSyncer(
                ssh_client=OfflineSSHClient(),
                remote_dir="/home/root/.local/share/remarkable/xochitl",
                local_dir=local_dir,
            )

            result = syncer.sync_or_skip(skip_verify=False)

            self.assertTrue(result.skipped)
            self.assertIn("Connection timed out", result.skip_reason or "")

    def test_sync_or_skip_skips_when_rsync_reports_offline_host(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            local_dir = Path(tmp)
            syncer = XochitlSyncer(
                ssh_client=FakeSSHClient(),
                remote_dir="/home/root/.local/share/remarkable/xochitl",
                local_dir=local_dir,
            )

            with patch("app.remarkable.sync.subprocess.run") as run_mock:
                run_mock.side_effect = subprocess.CalledProcessError(
                    returncode=255,
                    cmd=["rsync"],
                    stderr="ssh: connect to host 10.0.0.50 port 22: Connection refused",
                )

                result = syncer.sync_or_skip(skip_verify=True)

            self.assertTrue(result.skipped)
            self.assertIn("Connection refused", result.skip_reason or "")

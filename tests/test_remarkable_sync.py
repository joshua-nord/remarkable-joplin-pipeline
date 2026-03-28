from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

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

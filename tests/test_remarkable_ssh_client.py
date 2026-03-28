from __future__ import annotations

import unittest
from pathlib import Path

from app.remarkable.ssh_client import SSHClient


class RemarkableSSHClientTests(unittest.TestCase):
    def test_base_command_contains_identity_host_and_port(self) -> None:
        client = SSHClient(
            host="10.0.0.50",
            identity_file=Path("/tmp/test-key"),
            user="root",
            port=22,
            connect_timeout=10,
        )

        command = client.base_command()

        self.assertIn("ssh", command)
        self.assertIn("/tmp/test-key", command)
        self.assertIn("root@10.0.0.50", command)
        self.assertIn("22", command)

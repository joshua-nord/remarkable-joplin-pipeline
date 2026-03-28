from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from app.remarkable.exceptions import RemarkableConfigurationError


@dataclass(slots=True)
class RemarkableSyncSettings:
    host: str
    ssh_key_path: Path
    ssh_user: str
    ssh_port: int
    ssh_connect_timeout: int
    remote_dir: str
    local_dir: Path


@dataclass(slots=True)
class RemarkableExportSettings:
    xochitl_dir: Path
    export_dir: Path
    state_dir: Path
    rm2pdf_path: Path


def load_sync_settings() -> RemarkableSyncSettings:
    load_dotenv()

    host = os.getenv("REMARKABLE_HOST", "").strip()
    ssh_key_path = os.getenv("REMARKABLE_SSH_KEY_PATH", "").strip()
    ssh_user = os.getenv("REMARKABLE_SSH_USER", "root").strip()
    ssh_port = int(os.getenv("REMARKABLE_SSH_PORT", "22"))
    ssh_connect_timeout = int(os.getenv("REMARKABLE_SSH_CONNECT_TIMEOUT", "10"))
    remote_dir = os.getenv(
        "REMARKABLE_REMOTE_DIR",
        "/home/root/.local/share/remarkable/xochitl",
    ).strip()
    local_dir = Path(os.getenv("XOCHITL_DIR", "/data/xochitl"))

    if not host:
        raise RemarkableConfigurationError("REMARKABLE_HOST is required")
    if not ssh_key_path:
        raise RemarkableConfigurationError("REMARKABLE_SSH_KEY_PATH is required")

    key_path = Path(ssh_key_path).expanduser()
    if not key_path.exists():
        raise RemarkableConfigurationError(f"SSH key does not exist: {key_path}")

    return RemarkableSyncSettings(
        host=host,
        ssh_key_path=key_path,
        ssh_user=ssh_user,
        ssh_port=ssh_port,
        ssh_connect_timeout=ssh_connect_timeout,
        remote_dir=remote_dir,
        local_dir=local_dir,
    )


def load_export_settings(*, require_rm2pdf: bool = True) -> RemarkableExportSettings:
    load_dotenv()

    xochitl_dir = Path(os.getenv("XOCHITL_DIR", "/data/xochitl"))
    export_dir = Path(os.getenv("EXPORT_DIR", "/data/exported"))
    state_dir = Path(os.getenv("STATE_DIR", "/data/state"))
    rm2pdf_path = Path(os.getenv("RM2PDF_PATH", "/usr/local/bin/rm2pdf")).expanduser()

    if not xochitl_dir.exists():
        raise RemarkableConfigurationError(f"XOCHITL_DIR does not exist: {xochitl_dir}")
    if require_rm2pdf and not rm2pdf_path.exists():
        raise RemarkableConfigurationError(f"rm2pdf executable does not exist: {rm2pdf_path}")

    return RemarkableExportSettings(
        xochitl_dir=xochitl_dir,
        export_dir=export_dir,
        state_dir=state_dir,
        rm2pdf_path=rm2pdf_path,
    )


def load_settings() -> RemarkableSyncSettings:
    return load_sync_settings()

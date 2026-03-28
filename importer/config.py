from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from importer.exceptions import PipelineConfigurationError


@dataclass(slots=True)
class Settings:
    joplin_api_url: str
    joplin_token: str
    joplin_notebook_name: str
    remarkable_host: str | None
    remarkable_ssh_key_path: Path | None
    remarkable_remote_dir: str
    rm2pdf_path: Path | None
    xochitl_dir: Path
    export_dir: Path
    state_db_path: Path


def load_settings() -> Settings:
    load_dotenv()

    joplin_api_url = os.getenv("JOPLIN_API_URL", "http://127.0.0.1:41184").rstrip("/")
    joplin_token = os.getenv("JOPLIN_TOKEN", "")
    joplin_notebook_name = os.getenv("JOPLIN_NOTEBOOK_NAME", "reMarkable")
    remarkable_host = os.getenv("REMARKABLE_HOST")
    remarkable_key = os.getenv("REMARKABLE_SSH_KEY_PATH")
    remarkable_remote_dir = os.getenv(
        "REMARKABLE_REMOTE_DIR",
        "/home/root/.local/share/remarkable/xochitl",
    )
    rm2pdf_path = os.getenv("RM2PDF_PATH")
    xochitl_dir = Path(os.getenv("XOCHITL_DIR", "/data/xochitl"))
    export_dir = Path(os.getenv("EXPORT_DIR", os.getenv("PDF_SCAN_DIR", "/data/exported")))
    state_db_path = Path(os.getenv("STATE_DB_PATH", os.path.join(os.getenv("STATE_DIR", "/data/state"), "imports.sqlite3")))

    if not joplin_token:
        raise PipelineConfigurationError("JOPLIN_TOKEN is required")
    if bool(remarkable_host) != bool(remarkable_key):
        raise PipelineConfigurationError("REMARKABLE_HOST and REMARKABLE_SSH_KEY_PATH must be set together")

    return Settings(
        joplin_api_url=joplin_api_url,
        joplin_token=joplin_token,
        joplin_notebook_name=joplin_notebook_name,
        remarkable_host=remarkable_host,
        remarkable_ssh_key_path=Path(remarkable_key) if remarkable_key else None,
        remarkable_remote_dir=remarkable_remote_dir,
        rm2pdf_path=Path(rm2pdf_path) if rm2pdf_path else None,
        xochitl_dir=xochitl_dir,
        export_dir=export_dir,
        state_db_path=state_db_path,
    )

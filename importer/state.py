from __future__ import annotations

import sqlite3
from pathlib import Path


class ImportStateStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS imported_files (
                sha256 TEXT PRIMARY KEY,
                file_path TEXT NOT NULL,
                source_modified_ts INTEGER NOT NULL,
                note_id TEXT NOT NULL,
                resource_id TEXT NOT NULL,
                imported_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def has_hash(self, sha256: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM imported_files WHERE sha256 = ?",
            (sha256,),
        ).fetchone()
        return row is not None

    def record_import(
        self,
        *,
        sha256: str,
        file_path: str,
        source_modified_ts: int,
        note_id: str,
        resource_id: str,
        imported_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO imported_files (
                sha256,
                file_path,
                source_modified_ts,
                note_id,
                resource_id,
                imported_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                sha256,
                file_path,
                source_modified_ts,
                note_id,
                resource_id,
                imported_at,
            ),
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

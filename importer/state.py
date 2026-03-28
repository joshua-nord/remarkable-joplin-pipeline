from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class ImportRecord:
    source_key: str
    source_uuid: str | None
    pdf_sha256: str
    file_path: str
    note_id: str
    resource_id: str
    imported_at: str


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
            CREATE TABLE IF NOT EXISTS imports (
                source_key TEXT PRIMARY KEY,
                source_uuid TEXT,
                pdf_sha256 TEXT NOT NULL,
                file_path TEXT NOT NULL,
                note_id TEXT NOT NULL,
                resource_id TEXT NOT NULL,
                imported_at TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def get_import(self, source_key: str) -> ImportRecord | None:
        row = self._conn.execute(
            """
            SELECT source_key, source_uuid, pdf_sha256, file_path, note_id, resource_id, imported_at
            FROM imports
            WHERE source_key = ?
            """,
            (source_key,),
        ).fetchone()
        if row is None:
            return None
        return ImportRecord(
            source_key=row["source_key"],
            source_uuid=row["source_uuid"],
            pdf_sha256=row["pdf_sha256"],
            file_path=row["file_path"],
            note_id=row["note_id"],
            resource_id=row["resource_id"],
            imported_at=row["imported_at"],
        )

    def record_import(
        self,
        *,
        source_key: str,
        source_uuid: str | None,
        pdf_sha256: str,
        file_path: str,
        note_id: str,
        resource_id: str,
        imported_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO imports (
                source_key,
                source_uuid,
                pdf_sha256,
                file_path,
                note_id,
                resource_id,
                imported_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source_key,
                source_uuid,
                pdf_sha256,
                file_path,
                note_id,
                resource_id,
                imported_at,
            ),
        )
        self._conn.commit()

    def upsert_recovered_import(
        self,
        *,
        source_key: str,
        source_uuid: str | None,
        pdf_sha256: str,
        file_path: str,
        note_id: str,
        resource_id: str,
        imported_at: str,
    ) -> ImportRecord:
        self.record_import(
            source_key=source_key,
            source_uuid=source_uuid,
            pdf_sha256=pdf_sha256,
            file_path=file_path,
            note_id=note_id,
            resource_id=resource_id,
            imported_at=imported_at,
        )
        return ImportRecord(
            source_key=source_key,
            source_uuid=source_uuid,
            pdf_sha256=pdf_sha256,
            file_path=file_path,
            note_id=note_id,
            resource_id=resource_id,
            imported_at=imported_at,
        )

    def close(self) -> None:
        self._conn.close()

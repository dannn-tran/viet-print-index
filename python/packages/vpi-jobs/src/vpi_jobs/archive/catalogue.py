"""SQLite catalogue for archived files and optional source identities."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ArchiveIssue:
    publication_id: str
    issue_id: str
    published_on: str


@dataclass(frozen=True)
class ArchiveAsset:
    """One file known to the archive, with optional issue/page metadata."""

    asset_id: str
    source_url: str
    relative_path: str
    publication_id: str | None
    issue_id: str | None
    page_id: str | None
    width: int | None
    height: int | None
    size_bytes: int | None


class ArchiveCatalogue:
    """Own the SQLite connection that records archive and Veridian metadata."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path)
        try:
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._create_schema()
        except Exception:
            self._connection.close()
            raise

    def _create_schema(self) -> None:
        with self._connection:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS issues (
                    publication_id TEXT NOT NULL,
                    issue_id TEXT NOT NULL,
                    published_on TEXT NOT NULL,
                    PRIMARY KEY (publication_id, issue_id)
                );

                CREATE TABLE IF NOT EXISTS assets (
                    asset_id TEXT NOT NULL PRIMARY KEY,
                    source_url TEXT NOT NULL,
                    relative_path TEXT NOT NULL UNIQUE,
                    publication_id TEXT,
                    issue_id TEXT,
                    page_id TEXT,
                    width INTEGER,
                    height INTEGER,
                    size_bytes INTEGER,
                    CHECK (
                        (publication_id IS NULL AND issue_id IS NULL AND page_id IS NULL)
                        OR
                        (publication_id IS NOT NULL AND issue_id IS NOT NULL AND page_id IS NOT NULL)
                    ),
                    FOREIGN KEY (publication_id, issue_id)
                        REFERENCES issues (publication_id, issue_id)
                );
                """
            )

    def record_issue(
        self, publication_id: str, issue_id: str, published_on: str
    ) -> None:
        """Persist discovered issue identity, even before any page is downloaded."""
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO issues (publication_id, issue_id, published_on)
                VALUES (?, ?, ?)
                ON CONFLICT (publication_id, issue_id)
                DO UPDATE SET published_on = excluded.published_on
                """,
                (publication_id, issue_id, published_on),
            )

    def record_discovered_asset(self, asset: ArchiveAsset) -> None:
        """Persist current discovery metadata and clear stale availability."""
        with self._connection:
            self._connection.execute(
                """
                INSERT INTO assets (
                    asset_id, source_url, relative_path, publication_id, issue_id,
                    page_id, width, height, size_bytes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (asset_id) DO UPDATE SET
                    source_url = excluded.source_url,
                    relative_path = excluded.relative_path,
                    publication_id = excluded.publication_id,
                    issue_id = excluded.issue_id,
                    page_id = excluded.page_id,
                    width = excluded.width,
                    height = excluded.height,
                    size_bytes = excluded.size_bytes
                """,
                (
                    asset.asset_id,
                    asset.source_url,
                    asset.relative_path,
                    asset.publication_id,
                    asset.issue_id,
                    asset.page_id,
                    asset.width,
                    asset.height,
                    asset.size_bytes,
                ),
            )

    def mark_asset_available(self, asset_id: str, size_bytes: int) -> None:
        """Record that the final local file was published successfully."""
        with self._connection:
            cursor = self._connection.execute(
                "UPDATE assets SET size_bytes = ? WHERE asset_id = ?",
                (size_bytes, asset_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"No discovered archive asset {asset_id!r}")

    def get_asset(self, asset_id: str) -> ArchiveAsset | None:
        row = self._connection.execute(
            """
            SELECT asset_id, source_url, relative_path, publication_id, issue_id,
                   page_id, width, height, size_bytes
            FROM assets WHERE asset_id = ?
            """,
            (asset_id,),
        ).fetchone()
        if row is None:
            return None
        return ArchiveAsset(**dict(row))

    def get_issue(self, publication_id: str, issue_id: str) -> ArchiveIssue | None:
        row = self._connection.execute(
            """
            SELECT publication_id, issue_id, published_on
            FROM issues WHERE publication_id = ? AND issue_id = ?
            """,
            (publication_id, issue_id),
        ).fetchone()
        if row is None:
            return None
        return ArchiveIssue(**dict(row))

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> ArchiveCatalogue:
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self.close()

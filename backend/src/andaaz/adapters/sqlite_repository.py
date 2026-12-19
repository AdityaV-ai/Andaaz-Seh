"""Local recipe store: one SQLite file. Mirrors the DynamoDB adapter's behaviour."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from andaaz.adapters.record_updates import is_expired, with_fields, with_transition
from andaaz.ports import RecordNotFound
from andaaz.records import RecipeRecord
from andaaz.status import Status

_SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    recipe_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    doc TEXT NOT NULL
)
"""


class SqliteRecipeRepository:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        self._lock = threading.Lock()
        with self._connect() as conn:
            conn.execute(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def create(self, record: RecipeRecord) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO recipes (recipe_id, status, expires_at, doc) VALUES (?, ?, ?, ?)",
                (record.recipe_id, record.status.value, record.expires_at, record.model_dump_json()),
            )

    def _load(self, conn: sqlite3.Connection, recipe_id: str) -> RecipeRecord:
        row = conn.execute("SELECT doc FROM recipes WHERE recipe_id = ?", (recipe_id,)).fetchone()
        if row is None:
            raise RecordNotFound(recipe_id)
        record = RecipeRecord.model_validate_json(row[0])
        if is_expired(record):
            raise RecordNotFound(recipe_id)
        return record

    def _save(self, conn: sqlite3.Connection, record: RecipeRecord) -> None:
        conn.execute(
            "UPDATE recipes SET status = ?, expires_at = ?, doc = ? WHERE recipe_id = ?",
            (record.status.value, record.expires_at, record.model_dump_json(), record.recipe_id),
        )

    def get(self, recipe_id: str) -> RecipeRecord:
        with self._connect() as conn:
            return self._load(conn, recipe_id)

    def get_many(self, recipe_ids: list[str]) -> list[RecipeRecord]:
        out = []
        with self._connect() as conn:
            for rid in recipe_ids:
                try:
                    out.append(self._load(conn, rid))
                except RecordNotFound:
                    continue
        return out

    def transition(self, recipe_id: str, expected: Status, target: Status, **fields) -> bool:
        with self._lock, self._connect() as conn:
            record = self._load(conn, recipe_id)
            if record.status != expected:
                return False
            self._save(conn, with_transition(record, target, **fields))
            return True

    def update(self, recipe_id: str, **fields) -> RecipeRecord:
        with self._lock, self._connect() as conn:
            updated = with_fields(self._load(conn, recipe_id), **fields)
            self._save(conn, updated)
            return updated

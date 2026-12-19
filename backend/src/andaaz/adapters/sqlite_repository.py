"""Local stores on one SQLite file: recipes, authors, comments. Mirror the DynamoDB adapters' behaviour."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from andaaz.adapters.record_updates import is_expired, with_fields, with_transition
from andaaz.community_models import Author, Comment
from andaaz.ports import RecordNotFound
from andaaz.records import RecipeRecord, Visibility
from andaaz.status import Status

_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS recipes (
        recipe_id TEXT PRIMARY KEY,
        status TEXT NOT NULL,
        expires_at INTEGER,
        doc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS authors (
        token_hash TEXT PRIMARY KEY,
        author_id TEXT NOT NULL,
        doc TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS comments (
        recipe_id TEXT NOT NULL,
        comment_id TEXT NOT NULL,
        doc TEXT NOT NULL,
        PRIMARY KEY (recipe_id, comment_id)
    )""",
]

# Columns added after the first local databases were created (round 002): applied in place.
_MIGRATIONS = {
    "visibility": "ALTER TABLE recipes ADD COLUMN visibility TEXT NOT NULL DEFAULT 'unlisted'",
    "published_at": "ALTER TABLE recipes ADD COLUMN published_at TEXT",
}


class SqliteDatabase:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        with self.connect() as conn:
            for statement in _SCHEMA:
                conn.execute(statement)
            columns = {row[1]: row for row in conn.execute("PRAGMA table_info(recipes)")}
            for column, statement in _MIGRATIONS.items():
                if column not in columns:
                    conn.execute(statement)
            # Round 001 databases declared expires_at NOT NULL; published recipes need NULL (kept forever).
            # SQLite can't relax a constraint in place, so rebuild the table once.
            if columns.get("expires_at", (0, 0, 0, 0))[3] == 1:
                conn.executescript(
                    """
                    BEGIN;
                    CREATE TABLE recipes_v2 (
                        recipe_id TEXT PRIMARY KEY, status TEXT NOT NULL, expires_at INTEGER, doc TEXT NOT NULL,
                        visibility TEXT NOT NULL DEFAULT 'unlisted', published_at TEXT
                    );
                    INSERT INTO recipes_v2 (recipe_id, status, expires_at, doc, visibility, published_at)
                        SELECT recipe_id, status, expires_at, doc, visibility, published_at FROM recipes;
                    DROP TABLE recipes;
                    ALTER TABLE recipes_v2 RENAME TO recipes;
                    COMMIT;
                    """
                )
            conn.execute("CREATE INDEX IF NOT EXISTS recipes_feed ON recipes (visibility, published_at)")

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn


class SqliteRecipeRepository:
    def __init__(self, path_or_db: Path | SqliteDatabase):
        self._db = path_or_db if isinstance(path_or_db, SqliteDatabase) else SqliteDatabase(path_or_db)

    def _row(self, record: RecipeRecord) -> tuple:
        return (record.status.value, record.expires_at, record.visibility.value, record.published_at, record.model_dump_json())

    def create(self, record: RecipeRecord) -> None:
        with self._db.lock, self._db.connect() as conn:
            conn.execute(
                "INSERT INTO recipes (recipe_id, status, expires_at, visibility, published_at, doc) VALUES (?, ?, ?, ?, ?, ?)",
                (record.recipe_id, *self._row(record)),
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
            "UPDATE recipes SET status = ?, expires_at = ?, visibility = ?, published_at = ?, doc = ? WHERE recipe_id = ?",
            (*self._row(record), record.recipe_id),
        )

    def get(self, recipe_id: str) -> RecipeRecord:
        with self._db.connect() as conn:
            return self._load(conn, recipe_id)

    def get_many(self, recipe_ids: list[str]) -> list[RecipeRecord]:
        out = []
        with self._db.connect() as conn:
            for rid in recipe_ids:
                try:
                    out.append(self._load(conn, rid))
                except RecordNotFound:
                    continue
        return out

    def transition(self, recipe_id: str, expected: Status, target: Status, **fields) -> bool:
        with self._db.lock, self._db.connect() as conn:
            record = self._load(conn, recipe_id)
            if record.status != expected:
                return False
            self._save(conn, with_transition(record, target, **fields))
            return True

    def update(self, recipe_id: str, **fields) -> RecipeRecord:
        with self._db.lock, self._db.connect() as conn:
            updated = with_fields(self._load(conn, recipe_id), **fields)
            self._save(conn, updated)
            return updated

    def list_public(self, limit: int) -> list[RecipeRecord]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT doc FROM recipes WHERE visibility = ? ORDER BY published_at DESC LIMIT ?",
                (Visibility.PUBLIC.value, limit),
            ).fetchall()
        return [RecipeRecord.model_validate_json(r[0]) for r in rows]


class SqliteAuthorRepository:
    def __init__(self, db: SqliteDatabase):
        self._db = db

    def create(self, author: Author) -> None:
        with self._db.lock, self._db.connect() as conn:
            conn.execute(
                "INSERT INTO authors (token_hash, author_id, doc) VALUES (?, ?, ?)",
                (author.token_hash, author.author_id, author.model_dump_json()),
            )

    def by_token_hash(self, token_hash: str) -> Author | None:
        with self._db.connect() as conn:
            row = conn.execute("SELECT doc FROM authors WHERE token_hash = ?", (token_hash,)).fetchone()
        return Author.model_validate_json(row[0]) if row else None

    def rename(self, token_hash: str, display_name: str) -> Author:
        with self._db.lock, self._db.connect() as conn:
            row = conn.execute("SELECT doc FROM authors WHERE token_hash = ?", (token_hash,)).fetchone()
            if not row:
                raise RecordNotFound(token_hash)
            author = Author.model_validate_json(row[0]).model_copy(update={"display_name": display_name})
            conn.execute("UPDATE authors SET doc = ? WHERE token_hash = ?", (author.model_dump_json(), token_hash))
            return author


class SqliteCommentRepository:
    def __init__(self, db: SqliteDatabase):
        self._db = db

    def add(self, comment: Comment) -> None:
        with self._db.lock, self._db.connect() as conn:
            conn.execute(
                "INSERT INTO comments (recipe_id, comment_id, doc) VALUES (?, ?, ?)",
                (comment.recipe_id, comment.comment_id, comment.model_dump_json()),
            )

    def list_for_recipe(self, recipe_id: str, limit: int = 200) -> list[Comment]:
        with self._db.connect() as conn:
            rows = conn.execute(
                "SELECT doc FROM comments WHERE recipe_id = ? ORDER BY comment_id LIMIT ?", (recipe_id, limit)
            ).fetchall()
        return [Comment.model_validate_json(r[0]) for r in rows]

    def get(self, recipe_id: str, comment_id: str) -> Comment | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT doc FROM comments WHERE recipe_id = ? AND comment_id = ?", (recipe_id, comment_id)
            ).fetchone()
        return Comment.model_validate_json(row[0]) if row else None

    def save(self, comment: Comment) -> None:
        with self._db.lock, self._db.connect() as conn:
            conn.execute(
                "UPDATE comments SET doc = ? WHERE recipe_id = ? AND comment_id = ?",
                (comment.model_dump_json(), comment.recipe_id, comment.comment_id),
            )

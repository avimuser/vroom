from __future__ import annotations

import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import sqlite_vec

from vroom.db.schema import BASE_SCHEMA_SQL, SCHEMA_VERSION


class Database:
    """Thread-safe unified SQLite database manager with WAL, FTS5, and sqlite-vec."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._vec_available = False
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        conn.execute("PRAGMA busy_timeout=5000;")
        try:
            conn.enable_load_extension(True)
            sqlite_vec.load(conn)
            conn.enable_load_extension(False)
            self._vec_available = True
        except Exception:
            self._vec_available = False
        return conn

    @property
    def vec_available(self) -> bool:
        return self._vec_available

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                yield conn
                if conn.in_transaction:
                    conn.execute("COMMIT;")
            except Exception:
                if conn.in_transaction:
                    conn.execute("ROLLBACK;")
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(BASE_SCHEMA_SQL)
            finally:
                conn.close()
        with self.write() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO app_meta(key, value) VALUES ('schema_version', ?)",
                (SCHEMA_VERSION,),
            )
            conn.execute(
                "INSERT OR IGNORE INTO app_meta(key, value) VALUES ('next_todo_seq', '101')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO app_meta(key, value) VALUES ('device_id', ?)",
                (str(uuid.uuid4()),),
            )

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        with self.read() as conn:
            row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self.write() as conn:
            conn.execute(
                "INSERT INTO app_meta(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def ensure_vec_table(self, dim: int) -> bool:
        """Create or recreate rag_chunks_vec for the active embedding dimension."""
        if not self._vec_available or dim <= 0:
            return False
        current_dim = self.get_meta("embedding_dim")
        with self.write() as conn:
            if current_dim != str(dim):
                conn.execute("DROP TABLE IF EXISTS rag_chunks_vec;")
                conn.execute(
                    f"CREATE VIRTUAL TABLE rag_chunks_vec USING vec0("
                    f"chunk_id INTEGER PRIMARY KEY, embedding float[{int(dim)}])"
                )
                conn.execute(
                    "INSERT INTO app_meta(key, value) VALUES ('embedding_dim', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(dim),),
                )
            else:
                # Ensure table exists even if DB was partially initialized
                exists = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name = 'rag_chunks_vec'"
                ).fetchone()
                if not exists:
                    conn.execute(
                        f"CREATE VIRTUAL TABLE rag_chunks_vec USING vec0("
                        f"chunk_id INTEGER PRIMARY KEY, embedding float[{int(dim)}])"
                    )
        return True

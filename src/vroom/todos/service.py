from __future__ import annotations

import uuid as uuid_lib
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from vroom.db.database import Database


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass
class TodoItem:
    uuid: str
    display_id: str
    title: str
    completed: bool
    project: str | None
    source_note: str | None
    created_at: str
    updated_at: str
    deleted_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_row(cls, row) -> "TodoItem":
        return cls(
            uuid=row["uuid"],
            display_id=row["display_id"],
            title=row["title"],
            completed=bool(row["completed"]),
            project=row["project"],
            source_note=row["source_note"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            deleted_at=row["deleted_at"],
        )


class TodoService:
    """SQLite-backed todo manager with stable UUIDs, T-xxx display IDs, and LWW P2P merge."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def _next_display_id(self, conn) -> str:
        row = conn.execute("SELECT value FROM app_meta WHERE key = 'next_todo_seq'").fetchone()
        seq = int(row["value"]) if row else 101
        while True:
            candidate = f"T-{seq}"
            exists = conn.execute(
                "SELECT 1 FROM todos WHERE display_id = ?", (candidate,)
            ).fetchone()
            seq += 1
            if not exists:
                conn.execute(
                    "INSERT INTO app_meta(key, value) VALUES ('next_todo_seq', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (str(seq),),
                )
                return candidate

    def create(
        self,
        title: str,
        project: str | None = None,
        source_note: str | None = None,
    ) -> TodoItem:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Todo title cannot be empty")
        clean_project = project.strip() if project and project.strip() else None
        now = utc_now_iso()
        todo_uuid = str(uuid_lib.uuid4())
        with self.db.write() as conn:
            display_id = self._next_display_id(conn)
            conn.execute(
                """
                INSERT INTO todos(uuid, display_id, title, completed, project, source_note, created_at, updated_at, deleted_at)
                VALUES (?, ?, ?, 0, ?, ?, ?, ?, NULL)
                """,
                (todo_uuid, display_id, clean_title, clean_project, source_note, now, now),
            )
            row = conn.execute("SELECT * FROM todos WHERE uuid = ?", (todo_uuid,)).fetchone()
            return TodoItem.from_row(row)

    def get_by_display_id(self, display_id: str) -> TodoItem | None:
        with self.db.read() as conn:
            row = conn.execute(
                "SELECT * FROM todos WHERE display_id = ? AND deleted_at IS NULL",
                (display_id,),
            ).fetchone()
            return TodoItem.from_row(row) if row else None

    def get_by_uuid(self, todo_uuid: str, *, include_deleted: bool = False) -> TodoItem | None:
        sql = "SELECT * FROM todos WHERE uuid = ?"
        if not include_deleted:
            sql += " AND deleted_at IS NULL"
        with self.db.read() as conn:
            row = conn.execute(sql, (todo_uuid,)).fetchone()
            return TodoItem.from_row(row) if row else None

    def list_todos(
        self,
        *,
        query: str = "",
        project: str | None = None,
        no_project_only: bool = False,
        completed: bool | None = None,
        include_deleted: bool = False,
        limit: int = 500,
    ) -> list[TodoItem]:
        clauses: list[str] = []
        params: list[object] = []

        if not include_deleted:
            clauses.append("deleted_at IS NULL")
        if no_project_only:
            clauses.append("project IS NULL")
        elif project is not None:
            clauses.append("project = ?")
            params.append(project)
        if completed is not None:
            clauses.append("completed = ?")
            params.append(1 if completed else 0)
        if query.strip():
            q = f"%{query.strip()}%"
            clauses.append("(title LIKE ? OR display_id LIKE ? OR COALESCE(project, '') LIKE ?)")
            params.extend([q, q, q])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM todos {where} ORDER BY completed ASC, updated_at DESC LIMIT ?"
        params.append(limit)
        with self.db.read() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [TodoItem.from_row(r) for r in rows]

    def update(
        self,
        todo_uuid: str,
        *,
        title: str | None = None,
        completed: bool | None = None,
        project: str | None = ...,  # type: ignore[assignment]
    ) -> TodoItem | None:
        now = utc_now_iso()
        with self.db.write() as conn:
            row = conn.execute(
                "SELECT * FROM todos WHERE uuid = ? AND deleted_at IS NULL",
                (todo_uuid,),
            ).fetchone()
            if not row:
                return None
            new_title = title.strip() if title is not None else row["title"]
            if not new_title:
                raise ValueError("Todo title cannot be empty")
            new_completed = int(completed) if completed is not None else row["completed"]
            if project is ...:
                new_project = row["project"]
            else:
                new_project = project.strip() if isinstance(project, str) and project.strip() else None
            conn.execute(
                """
                UPDATE todos
                SET title = ?, completed = ?, project = ?, updated_at = ?
                WHERE uuid = ?
                """,
                (new_title, new_completed, new_project, now, todo_uuid),
            )
            updated = conn.execute("SELECT * FROM todos WHERE uuid = ?", (todo_uuid,)).fetchone()
            return TodoItem.from_row(updated)

    def toggle_completed(self, todo_uuid: str) -> TodoItem | None:
        item = self.get_by_uuid(todo_uuid)
        if not item:
            return None
        return self.update(todo_uuid, completed=not item.completed)

    def toggle_by_display_id(self, display_id: str) -> TodoItem | None:
        item = self.get_by_display_id(display_id)
        if not item:
            return None
        return self.update(item.uuid, completed=not item.completed)

    def delete(self, todo_uuid: str) -> bool:
        """Soft-delete todo so deletion propagates to P2P sync peers."""
        now = utc_now_iso()
        with self.db.write() as conn:
            cur = conn.execute(
                """
                UPDATE todos
                SET deleted_at = ?, updated_at = ?
                WHERE uuid = ? AND deleted_at IS NULL
                """,
                (now, now, todo_uuid),
            )
            return cur.rowcount > 0

    def list_for_sync(self, since: str | None = None) -> list[dict]:
        with self.db.read() as conn:
            if since:
                rows = conn.execute(
                    "SELECT * FROM todos WHERE updated_at >= ? ORDER BY updated_at ASC",
                    (since,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM todos ORDER BY updated_at ASC").fetchall()
            return [
                {
                    "uuid": r["uuid"],
                    "display_id": r["display_id"],
                    "title": r["title"],
                    "completed": bool(r["completed"]),
                    "project": r["project"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "deleted_at": r["deleted_at"],
                }
                for r in rows
            ]

    def merge_remote_todos(self, remote_todos: list[dict]) -> int:
        """Deterministic Last-Write-Wins merge keyed by uuid on ISO-8601 UTC updated_at."""
        merged_count = 0
        with self.db.write() as conn:
            for item in remote_todos:
                r_uuid = str(item.get("uuid", "")).strip()
                r_title = str(item.get("title", "")).strip()
                r_updated = str(item.get("updated_at", "")).strip()
                if not r_uuid or not r_title or not r_updated:
                    continue
                r_completed = 1 if item.get("completed") else 0
                raw_proj = item.get("project")
                r_project = str(raw_proj).strip() if raw_proj and str(raw_proj).strip() else None
                r_created = str(item.get("created_at") or r_updated)
                r_deleted = item.get("deleted_at")
                r_deleted = str(r_deleted) if r_deleted else None
                r_display = str(item.get("display_id") or "").strip()

                local = conn.execute("SELECT * FROM todos WHERE uuid = ?", (r_uuid,)).fetchone()
                if local is None:
                    # Ensure display_id does not collide with another UUID
                    if not r_display or conn.execute(
                        "SELECT 1 FROM todos WHERE display_id = ?", (r_display,)
                    ).fetchone():
                        r_display = self._next_display_id(conn)
                    conn.execute(
                        """
                        INSERT INTO todos(uuid, display_id, title, completed, project, source_note, created_at, updated_at, deleted_at)
                        VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?)
                        """,
                        (r_uuid, r_display, r_title, r_completed, r_project, r_created, r_updated, r_deleted),
                    )
                    merged_count += 1
                    continue

                l_updated = str(local["updated_at"])
                should_overwrite = False
                if r_updated > l_updated:
                    should_overwrite = True
                elif r_updated == l_updated:
                    # Deterministic tie-break: tombstone wins, then completed=1
                    l_del = local["deleted_at"] is not None
                    r_del = r_deleted is not None
                    if r_del and not l_del:
                        should_overwrite = True
                    elif r_del == l_del and r_completed > int(local["completed"]):
                        should_overwrite = True

                if should_overwrite:
                    conn.execute(
                        """
                        UPDATE todos
                        SET title = ?, completed = ?, project = ?, updated_at = ?, deleted_at = ?
                        WHERE uuid = ?
                        """,
                        (r_title, r_completed, r_project, r_updated, r_deleted, r_uuid),
                    )
                    merged_count += 1
        return merged_count

from __future__ import annotations

from dataclasses import dataclass

import httpx

from vroom.db.database import Database
from vroom.todos.service import TodoService, utc_now_iso


@dataclass(frozen=True)
class SyncResult:
    ok: bool
    message: str
    sent: int = 0
    received: int = 0
    merged: int = 0


def sync_with_peer(
    db: Database,
    todo_service: TodoService,
    peer_url: str,
    shared_token: str = "",
    timeout_s: float = 8.0,
) -> SyncResult:
    """Exchange todos with a configured peer and merge using last-write-wins."""
    base = peer_url.strip().rstrip("/")
    if not base:
        return SyncResult(ok=False, message="No peer URL configured (working offline)")
    if not (base.startswith("http://") or base.startswith("https://")):
        base = f"http://{base}"

    endpoint = f"{base}/api/v1/todos/sync"
    headers = {"Content-Type": "application/json"}
    if shared_token.strip():
        headers["Authorization"] = f"Bearer {shared_token.strip()}"

    local_todos = todo_service.list_for_sync(since=None)
    payload = {
        "device_id": db.get_meta("device_id", ""),
        "since": None,
        "todos": local_todos,
    }

    try:
        with httpx.Client(timeout=timeout_s) as client:
            resp = client.post(endpoint, json=payload, headers=headers)
        if resp.status_code == 401:
            msg = "Sync failed: invalid shared token"
            _record_sync_meta(db, base, "error", msg)
            return SyncResult(ok=False, message=msg)
        resp.raise_for_status()
        data = resp.json()
    except httpx.ConnectError:
        msg = f"Peer unreachable at {base}"
        _record_sync_meta(db, base, "offline", msg)
        return SyncResult(ok=False, message=msg)
    except httpx.TimeoutException:
        msg = f"Sync timed out contacting {base}"
        _record_sync_meta(db, base, "timeout", msg)
        return SyncResult(ok=False, message=msg)
    except Exception as exc:
        msg = f"Sync error: {exc}"
        _record_sync_meta(db, base, "error", msg)
        return SyncResult(ok=False, message=msg)

    remote_todos = data.get("todos", [])
    merged = todo_service.merge_remote_todos(remote_todos if isinstance(remote_todos, list) else [])
    now = utc_now_iso()
    _record_sync_meta(db, base, "ok", "", synced_at=now)
    return SyncResult(
        ok=True,
        message=f"Synced with {base} ({len(local_todos)} sent, {len(remote_todos)} received, {merged} updated)",
        sent=len(local_todos),
        received=len(remote_todos),
        merged=merged,
    )


def _record_sync_meta(
    db: Database,
    peer_url: str,
    status: str,
    error: str,
    *,
    synced_at: str | None = None,
) -> None:
    with db.write() as conn:
        conn.execute(
            """
            INSERT INTO sync_meta(peer_url, last_sync_at, last_status, last_error)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(peer_url) DO UPDATE SET
                last_sync_at = COALESCE(excluded.last_sync_at, sync_meta.last_sync_at),
                last_status = excluded.last_status,
                last_error = excluded.last_error
            """,
            (peer_url, synced_at, status, error),
        )

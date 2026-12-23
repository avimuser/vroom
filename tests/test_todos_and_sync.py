from __future__ import annotations

import time
from pathlib import Path

from vroom.db.database import Database
from vroom.todos.service import TodoService
from vroom.todos.sync_client import sync_with_peer
from vroom.todos.sync_server import TodoSyncServer


def test_todo_crud_and_project_filtering(tmp_path: Path) -> None:
    db = Database(tmp_path / "vroom.db")
    assert db.vec_available is True

    svc = TodoService(db)
    t1 = svc.create("Write docs", project="Work", source_note="Work/plan.md")
    t2 = svc.create("Buy groceries", project=None)
    assert t1.display_id == "T-101"
    assert t2.display_id == "T-102"

    assert len(svc.list_todos(project="Work")) == 1
    assert len(svc.list_todos(no_project_only=True)) == 1

    toggled = svc.toggle_by_display_id("T-101")
    assert toggled is not None and toggled.completed is True

    assert svc.delete(t2.uuid) is True
    assert len(svc.list_todos()) == 1
    assert len(svc.list_todos(include_deleted=True)) == 2


def test_p2p_todo_sync_lww_and_auth(tmp_path: Path) -> None:
    db_a = Database(tmp_path / "a.db")
    db_b = Database(tmp_path / "b.db")
    svc_a = TodoService(db_a)
    svc_b = TodoService(db_b)

    ta = svc_a.create("Task from A", project="Alpha")
    tb = svc_b.create("Task from B", project=None)

    server_b = TodoSyncServer(
        db_b,
        svc_b,
        host="127.0.0.1",
        port=0,  # OS-assigned ephemeral port
        shared_token="secret123",
    )
    ok, _msg = server_b.start()
    assert ok is True
    peer_url = f"http://127.0.0.1:{server_b.bound_port}"

    try:
        # Wrong token should fail cleanly
        bad = sync_with_peer(db_a, svc_a, peer_url, shared_token="wrong")
        assert bad.ok is False

        # Valid sync exchanges both todos
        res = sync_with_peer(db_a, svc_a, peer_url, shared_token="secret123")
        assert res.ok is True
        assert svc_a.get_by_uuid(tb.uuid) is not None
        assert svc_b.get_by_uuid(ta.uuid) is not None

        # LWW update on B propagates back to A
        time.sleep(0.01)
        svc_b.update(ta.uuid, title="Updated on B", completed=True)
        res2 = sync_with_peer(db_a, svc_a, peer_url, shared_token="secret123")
        assert res2.ok is True
        reloaded = svc_a.get_by_uuid(ta.uuid)
        assert reloaded is not None
        assert reloaded.title == "Updated on B"
        assert reloaded.completed is True

        # Soft delete on A propagates to B
        time.sleep(0.01)
        svc_a.delete(tb.uuid)
        res3 = sync_with_peer(db_a, svc_a, peer_url, shared_token="secret123")
        assert res3.ok is True
        assert svc_b.get_by_uuid(tb.uuid) is None
    finally:
        server_b.stop()

    # Offline peer degrades gracefully
    offline = sync_with_peer(db_a, svc_a, peer_url, shared_token="secret123", timeout_s=1.0)
    assert offline.ok is False
    assert "unreachable" in offline.message.lower()

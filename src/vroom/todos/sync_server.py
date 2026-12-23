from __future__ import annotations

import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from vroom.db.database import Database
from vroom.todos.service import TodoService, utc_now_iso


class TodoSyncServer:
    """Lightweight built-in HTTP API server for peer-to-peer todo-only sync."""

    def __init__(
        self,
        db: Database,
        todo_service: TodoService,
        *,
        host: str = "0.0.0.0",
        port: int = 8765,
        shared_token: str = "",
        on_todos_merged: Callable[[int], None] | None = None,
    ) -> None:
        self.db = db
        self.todo_service = todo_service
        self.host = host
        self.port = port
        self.shared_token = shared_token
        self.on_todos_merged = on_todos_merged
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def bound_port(self) -> int:
        if self._server is not None:
            return int(self._server.server_address[1])
        return self.port

    def start(self) -> tuple[bool, str]:
        if self.port < 0:
            return False, "Sync server disabled"
        if self._server is not None:
            return True, f"Listening on port {self.bound_port}"

        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args) -> None:  # noqa: A002
                return

            def _send_json(self, status: int, payload: dict) -> None:
                body = json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _check_auth(self) -> bool:
                token = outer.shared_token.strip()
                if not token:
                    return True
                header = self.headers.get("Authorization", "")
                return header == f"Bearer {token}"

            def do_GET(self) -> None:  # noqa: N802
                if self.path.rstrip("/") == "/api/v1/health":
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "status": "ok",
                            "app": "vroom",
                            "device_id": outer.db.get_meta("device_id", ""),
                        },
                    )
                    return
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

            def do_POST(self) -> None:  # noqa: N802
                if self.path.rstrip("/") != "/api/v1/todos/sync":
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                    return
                if not self._check_auth():
                    self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid shared token"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    data = json.loads(raw.decode("utf-8"))
                except (ValueError, json.JSONDecodeError):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                    return

                incoming = data.get("todos", [])
                if not isinstance(incoming, list):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "'todos' must be a list"})
                    return

                merged = outer.todo_service.merge_remote_todos(incoming)
                if merged > 0 and outer.on_todos_merged is not None:
                    try:
                        outer.on_todos_merged(merged)
                    except Exception:
                        pass

                since = data.get("since")
                local_todos = outer.todo_service.list_for_sync(
                    since=str(since) if since else None
                )
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "device_id": outer.db.get_meta("device_id", ""),
                        "server_time": utc_now_iso(),
                        "merged_count": merged,
                        "todos": local_todos,
                    },
                )

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
            self._server.daemon_threads = True
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return True, f"Listening on port {self.bound_port}"
        except OSError as exc:
            self._server = None
            return False, f"Could not start sync server on port {self.port}: {exc}"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def reconfigure(self, *, enabled: bool, port: int, shared_token: str) -> tuple[bool, str]:
        self.stop()
        self.port = port
        self.shared_token = shared_token
        if not enabled or port <= 0:
            return False, "Sync server disabled"
        return self.start()

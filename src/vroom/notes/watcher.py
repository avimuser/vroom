from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer


class _DebouncedMarkdownHandler(FileSystemEventHandler):
    def __init__(
        self,
        vault_root: Path,
        on_changed: Callable[[set[str], set[str]], None],
        debounce_s: float = 0.4,
    ) -> None:
        super().__init__()
        self._root = vault_root.resolve()
        self._on_changed = on_changed
        self._debounce_s = debounce_s
        self._lock = threading.Lock()
        self._modified: set[str] = set()
        self._deleted: set[str] = set()
        self._timer: threading.Timer | None = None

    def _to_rel(self, path_str: str) -> str | None:
        try:
            p = Path(path_str).resolve()
            rel = p.relative_to(self._root)
        except (ValueError, OSError):
            return None
        if any(part.startswith(".") for part in rel.parts):
            return None
        if p.suffix.lower() != ".md":
            return None
        return rel.as_posix()

    def _schedule(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._debounce_s, self._flush)
        self._timer.daemon = True
        self._timer.start()

    def _flush(self) -> None:
        with self._lock:
            mod = set(self._modified)
            dele = set(self._deleted)
            self._modified.clear()
            self._deleted.clear()
            self._timer = None
        if mod or dele:
            self._on_changed(mod, dele)

    def on_modified(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        rel = self._to_rel(str(event.src_path))
        if rel:
            with self._lock:
                self._deleted.discard(rel)
                self._modified.add(rel)
                self._schedule()

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        rel = self._to_rel(str(event.src_path))
        if rel:
            with self._lock:
                self._deleted.discard(rel)
                self._modified.add(rel)
                self._schedule()

    def on_deleted(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        rel = self._to_rel(str(event.src_path))
        if rel:
            with self._lock:
                self._modified.discard(rel)
                self._deleted.add(rel)
                self._schedule()

    def on_moved(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        old_rel = self._to_rel(str(event.src_path))
        new_rel = self._to_rel(str(getattr(event, "dest_path", "")))
        with self._lock:
            if old_rel:
                self._modified.discard(old_rel)
                self._deleted.add(old_rel)
            if new_rel:
                self._deleted.discard(new_rel)
                self._modified.add(new_rel)
            if old_rel or new_rel:
                self._schedule()


class VaultWatcher:
    """Watches the notes vault for .md changes with debouncing."""

    def __init__(
        self,
        vault_root: str | Path,
        on_changed: Callable[[set[str], set[str]], None],
        debounce_s: float = 0.4,
    ) -> None:
        self._root = Path(vault_root).expanduser().resolve()
        self._on_changed = on_changed
        self._debounce_s = debounce_s
        self._observer: Observer | None = None

    def start(self) -> None:
        if self._observer is not None:
            return
        self._root.mkdir(parents=True, exist_ok=True)
        handler = _DebouncedMarkdownHandler(self._root, self._on_changed, self._debounce_s)
        observer = Observer()
        observer.daemon = True
        observer.schedule(handler, str(self._root), recursive=True)
        observer.start()
        self._observer = observer

    def stop(self) -> None:
        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=2.0)
            self._observer = None

    def restart(self, new_root: str | Path) -> None:
        self.stop()
        self._root = Path(new_root).expanduser().resolve()
        self.start()

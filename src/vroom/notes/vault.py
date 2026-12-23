from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NoteInfo:
    rel_path: str  # POSIX relative path inside vault, e.g. "Work/roadmap.md" or "inbox.md"
    title: str
    project: str | None  # Top-level folder name, or None if at vault root
    abs_path: str
    mtime: float


def _sanitize_name(name: str, fallback: str = "Untitled") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or fallback


class Vault:
    """Plain-text Markdown notes vault where subfolders represent projects."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve_path(self, rel_path: str) -> Path:
        candidate = (self.root / rel_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError(f"Path escapes vault root: {rel_path}") from exc
        return candidate

    @staticmethod
    def project_for_rel_path(rel_path: str) -> str | None:
        parts = Path(rel_path).parts
        if len(parts) > 1:
            return parts[0]
        return None

    def list_projects(self) -> list[str]:
        if not self.root.exists():
            return []
        projects: list[str] = []
        for entry in sorted(self.root.iterdir(), key=lambda p: p.name.lower()):
            if entry.is_dir() and not entry.name.startswith("."):
                projects.append(entry.name)
        return projects

    def create_project(self, name: str) -> str:
        safe = _sanitize_name(name, "New Project")
        target = self.root / safe
        target.mkdir(parents=True, exist_ok=True)
        return safe

    def list_notes(self, project: str | None = None, *, root_only: bool = False) -> list[NoteInfo]:
        notes: list[NoteInfo] = []
        if not self.root.exists():
            return notes

        for path in self.root.rglob("*.md"):
            rel = path.relative_to(self.root)
            if any(part.startswith(".") for part in rel.parts):
                continue
            note_project = rel.parts[0] if len(rel.parts) > 1 else None
            if root_only and note_project is not None:
                continue
            if project is not None and note_project != project:
                continue
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            notes.append(
                NoteInfo(
                    rel_path=rel.as_posix(),
                    title=path.stem,
                    project=note_project,
                    abs_path=str(path),
                    mtime=mtime,
                )
            )
        notes.sort(key=lambda n: (-n.mtime, n.rel_path.lower()))
        return notes

    def read_note(self, rel_path: str) -> str:
        path = self.resolve_path(rel_path)
        if not path.exists():
            return ""
        return path.read_text(encoding="utf-8")

    def write_note(self, rel_path: str, content: str) -> NoteInfo:
        path = self.resolve_path(rel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(path)
        rel = path.relative_to(self.root)
        return NoteInfo(
            rel_path=rel.as_posix(),
            title=path.stem,
            project=rel.parts[0] if len(rel.parts) > 1 else None,
            abs_path=str(path),
            mtime=path.stat().st_mtime,
        )

    def create_note(self, title: str, project: str | None = None, content: str | None = None) -> NoteInfo:
        safe_title = _sanitize_name(title, "Untitled")
        folder = self.root / _sanitize_name(project, "Project") if project else self.root
        folder.mkdir(parents=True, exist_ok=True)
        candidate = folder / f"{safe_title}.md"
        counter = 2
        while candidate.exists():
            candidate = folder / f"{safe_title} {counter}.md"
            counter += 1
        initial = content if content is not None else f"# {safe_title}\n\n"
        rel_path = candidate.relative_to(self.root).as_posix()
        return self.write_note(rel_path, initial)

    def delete_note(self, rel_path: str) -> bool:
        path = self.resolve_path(rel_path)
        if path.exists() and path.is_file():
            path.unlink()
            return True
        return False

    def move_note(self, rel_path: str, target_project: str | None) -> NoteInfo:
        src = self.resolve_path(rel_path)
        if not src.exists():
            raise FileNotFoundError(f"Note not found: {rel_path}")
        dest_dir = self.root / _sanitize_name(target_project, "Project") if target_project else self.root
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        counter = 2
        while dest.exists() and dest != src:
            dest = dest_dir / f"{src.stem} {counter}{src.suffix}"
            counter += 1
        if dest != src:
            src.replace(dest)
        rel = dest.relative_to(self.root)
        return NoteInfo(
            rel_path=rel.as_posix(),
            title=dest.stem,
            project=rel.parts[0] if len(rel.parts) > 1 else None,
            abs_path=str(dest),
            mtime=dest.stat().st_mtime,
        )

    def rename_note(self, rel_path: str, new_title: str) -> NoteInfo:
        src = self.resolve_path(rel_path)
        if not src.exists():
            raise FileNotFoundError(f"Note not found: {rel_path}")
        safe_title = _sanitize_name(new_title, src.stem)
        dest = src.parent / f"{safe_title}.md"
        counter = 2
        while dest.exists() and dest != src:
            dest = src.parent / f"{safe_title} {counter}.md"
            counter += 1
        if dest != src:
            src.replace(dest)
        rel = dest.relative_to(self.root)
        return NoteInfo(
            rel_path=rel.as_posix(),
            title=dest.stem,
            project=rel.parts[0] if len(rel.parts) > 1 else None,
            abs_path=str(dest),
            mtime=dest.stat().st_mtime,
        )

    def ensure_welcome_note(self) -> NoteInfo | None:
        if self.list_notes():
            return None
        welcome = (
            "# Welcome to vroom\n\n"
            "Your notes are stored as plain Markdown (`.md`) files right on disk.\n\n"
            "## Quick Tips\n"
            "- **Projects:** Create a project in the sidebar to organize notes in subfolders.\n"
            "- **Inline Todos:** Type `@TODO(` anywhere in a note to link or create a tracked todo.\n"
            "- **Instant Search:** Press `Ctrl+K` to search across all notes with `ripgrep`.\n"
            "- **Local AI Chat:** Open the AI panel on the right to chat with your notes using `llama.cpp`.\n"
            "- **Voice Notes:** Click the microphone button to record co-located audio and transcribe locally.\n"
        )
        return self.create_note("Welcome", project=None, content=welcome)

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class SearchMatch:
    rel_path: str
    title: str
    project: str | None
    line_number: int
    line_text: str
    match_start: int
    match_end: int

    def to_dict(self) -> dict:
        return asdict(self)


def ripgrep_search(
    vault_root: str | Path,
    query: str,
    *,
    max_results: int = 80,
    rg_bin: str = "rg",
) -> list[SearchMatch]:
    """Run ripgrep (`rg --json`) over the vault directory for instant full-text search."""
    q = query.strip()
    if not q:
        return []

    root = Path(vault_root).expanduser().resolve()
    if not root.exists():
        return []

    binary = shutil.which(rg_bin) or rg_bin
    cmd = [
        binary,
        "--json",
        "--smart-case",
        "--fixed-strings",
        "--max-count",
        "10",
        "--glob",
        "*.md",
        "--glob",
        "!.*",
        "--",
        q,
        str(root),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5.0,
            check=False,
        )
    except (FileNotFoundError, subprocess.SubprocessError):
        return []

    results: list[SearchMatch] = []
    for line in proc.stdout.splitlines():
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") != "match":
            continue
        data = event.get("data", {})
        path_text = data.get("path", {}).get("text", "")
        if not path_text:
            continue
        try:
            rel = Path(path_text).resolve().relative_to(root)
        except ValueError:
            continue
        if any(part.startswith(".") for part in rel.parts):
            continue

        line_num = int(data.get("line_number", 1))
        line_text = str(data.get("lines", {}).get("text", "")).rstrip("\r\n")
        submatches = data.get("submatches", [])
        if submatches:
            m_start = int(submatches[0].get("start", 0))
            m_end = int(submatches[0].get("end", m_start))
        else:
            m_start, m_end = 0, 0

        project = rel.parts[0] if len(rel.parts) > 1 else None
        results.append(
            SearchMatch(
                rel_path=rel.as_posix(),
                title=rel.stem,
                project=project,
                line_number=line_num,
                line_text=line_text,
                match_start=m_start,
                match_end=m_end,
            )
        )
        if len(results) >= max_results:
            break

    return results

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


@dataclass(frozen=True)
class NoteChunk:
    heading: str
    chunk_index: int
    start_line: int
    end_line: int
    content: str
    content_hash: str


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_markdown(
    text: str,
    *,
    max_chars: int = 800,
    overlap_chars: int = 100,
) -> list[NoteChunk]:
    """Split a Markdown note by headings and paragraphs with line numbers and content hashes."""
    lines = text.splitlines()
    if not lines:
        return []

    # Group lines into (heading, start_line, end_line, paragraph_text)
    sections: list[tuple[str, int, int, str]] = []
    current_heading = ""
    buf: list[str] = []
    buf_start = 1

    def _flush(end_line: int) -> None:
        if not buf:
            return
        body = "\n".join(buf).strip()
        if body:
            sections.append((current_heading, buf_start, end_line, body))
        buf.clear()

    for idx, line in enumerate(lines, start=1):
        m = HEADING_RE.match(line)
        if m:
            _flush(idx - 1)
            current_heading = m.group(2).strip()
            buf_start = idx
            buf.append(line)
        elif not line.strip():
            _flush(idx - 1)
            buf_start = idx + 1
        else:
            if not buf:
                buf_start = idx
            buf.append(line)
    _flush(len(lines))

    # Merge small adjacent paragraphs under the same heading up to max_chars
    chunks: list[NoteChunk] = []
    acc_heading = ""
    acc_start = 1
    acc_end = 1
    acc_parts: list[str] = []
    acc_len = 0

    def _emit_chunk(heading: str, start_l: int, end_l: int, body: str) -> None:
        clean = body.strip()
        if not clean:
            return
        chunks.append(
            NoteChunk(
                heading=heading,
                chunk_index=len(chunks),
                start_line=start_l,
                end_line=end_l,
                content=clean,
                content_hash=sha256_text(f"{heading}\n{clean}"),
            )
        )

    for heading, s_line, e_line, para in sections:
        if len(para) > max_chars:
            if acc_parts:
                _emit_chunk(acc_heading, acc_start, acc_end, "\n\n".join(acc_parts))
                acc_parts.clear()
                acc_len = 0
            # Split oversized paragraph with overlap
            step = max(1, max_chars - overlap_chars)
            for pos in range(0, len(para), step):
                piece = para[pos : pos + max_chars]
                _emit_chunk(heading, s_line, e_line, piece)
                if pos + max_chars >= len(para):
                    break
            continue

        if acc_parts and (heading != acc_heading or acc_len + len(para) + 2 > max_chars):
            _emit_chunk(acc_heading, acc_start, acc_end, "\n\n".join(acc_parts))
            acc_parts.clear()
            acc_len = 0

        if not acc_parts:
            acc_heading = heading
            acc_start = s_line
        acc_end = e_line
        acc_parts.append(para)
        acc_len += len(para) + 2

    if acc_parts:
        _emit_chunk(acc_heading, acc_start, acc_end, "\n\n".join(acc_parts))

    return chunks

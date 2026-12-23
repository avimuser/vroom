from __future__ import annotations

import struct
from datetime import datetime, timezone
from pathlib import Path

from vroom.db.database import Database
from vroom.notes.vault import Vault
from vroom.rag.chunker import chunk_markdown, sha256_text
from vroom.rag.embedder import Embedder


def _pack_f32(vec: list[float]) -> bytes:
    return struct.pack(f"<{len(vec)}f", *vec)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class IncrementalIndexer:
    """Incremental RAG indexer: hashes files and chunks so only changed chunks are re-embedded."""

    def __init__(self, db: Database, vault: Vault, embedder: Embedder | None = None) -> None:
        self.db = db
        self.vault = vault
        self.embedder = embedder

    def index_file(self, rel_path: str) -> dict[str, int]:
        """Incrementally index a single Markdown note. Returns counts of reused/embedded/deleted chunks."""
        abs_path = self.vault.resolve_path(rel_path)
        if not abs_path.exists() or not abs_path.is_file():
            self.remove_file(rel_path)
            return {"reused": 0, "embedded": 0, "deleted": 1}

        content = abs_path.read_text(encoding="utf-8", errors="replace")
        file_hash = sha256_text(content)
        mtime = abs_path.stat().st_mtime
        project = Vault.project_for_rel_path(rel_path)

        with self.db.read() as conn:
            existing_file = conn.execute(
                "SELECT file_hash FROM notes_index WHERE rel_path = ?",
                (rel_path,),
            ).fetchone()
            if existing_file and existing_file["file_hash"] == file_hash:
                return {"reused": 0, "embedded": 0, "deleted": 0}

            existing_chunks = conn.execute(
                "SELECT id, content_hash FROM rag_chunks WHERE rel_path = ?",
                (rel_path,),
            ).fetchall()

            # Check if existing chunks already have embeddings in rag_chunks_vec
            has_vec_table = (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name = 'rag_chunks_vec'"
                ).fetchone()
                is not None
            )
            existing_vec_by_hash: dict[str, bytes] = {}
            if has_vec_table and existing_chunks:
                ids = [r["id"] for r in existing_chunks]
                placeholders = ",".join("?" for _ in ids)
                vec_rows = conn.execute(
                    f"SELECT chunk_id, embedding FROM rag_chunks_vec WHERE chunk_id IN ({placeholders})",
                    ids,
                ).fetchall()
                id_to_hash = {r["id"]: r["content_hash"] for r in existing_chunks}
                for vr in vec_rows:
                    h = id_to_hash.get(vr["chunk_id"])
                    if h:
                        existing_vec_by_hash[h] = bytes(vr["embedding"])

        new_chunks = chunk_markdown(content)
        # Identify chunks whose content_hash needs a fresh embedding
        to_embed_indices: list[int] = []
        to_embed_texts: list[str] = []
        for idx, ch in enumerate(new_chunks):
            if ch.content_hash not in existing_vec_by_hash:
                to_embed_indices.append(idx)
                to_embed_texts.append(ch.content)

        new_vectors_by_idx: dict[int, bytes] = {}
        embedded_count = 0
        if to_embed_texts and self.embedder is not None and self.embedder.is_configured:
            vecs = self.embedder.embed_texts(to_embed_texts)
            if vecs and len(vecs) == len(to_embed_texts):
                dim = len(vecs[0])
                if self.db.ensure_vec_table(dim):
                    for idx, vec in zip(to_embed_indices, vecs):
                        new_vectors_by_idx[idx] = _pack_f32(vec)
                    embedded_count = len(vecs)

        now = _utc_now()
        old_ids = [r["id"] for r in existing_chunks]
        reused_count = 0

        with self.db.write() as conn:
            has_vec_now = (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name = 'rag_chunks_vec'"
                ).fetchone()
                is not None
            )
            if old_ids:
                placeholders = ",".join("?" for _ in old_ids)
                if has_vec_now:
                    conn.execute(
                        f"DELETE FROM rag_chunks_vec WHERE chunk_id IN ({placeholders})",
                        old_ids,
                    )
                conn.execute(
                    f"DELETE FROM rag_chunks WHERE id IN ({placeholders})",
                    old_ids,
                )

            for idx, ch in enumerate(new_chunks):
                cur = conn.execute(
                    """
                    INSERT INTO rag_chunks(rel_path, project, heading, chunk_index, start_line, end_line, content, content_hash, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rel_path,
                        project,
                        ch.heading,
                        ch.chunk_index,
                        ch.start_line,
                        ch.end_line,
                        ch.content,
                        ch.content_hash,
                        now,
                    ),
                )
                chunk_id = cur.lastrowid
                if has_vec_now and chunk_id is not None:
                    blob = new_vectors_by_idx.get(idx)
                    if blob is None and ch.content_hash in existing_vec_by_hash:
                        blob = existing_vec_by_hash[ch.content_hash]
                        reused_count += 1
                    if blob is not None:
                        conn.execute(
                            "INSERT INTO rag_chunks_vec(chunk_id, embedding) VALUES (?, ?)",
                            (chunk_id, blob),
                        )

            conn.execute(
                """
                INSERT INTO notes_index(rel_path, project, file_hash, mtime, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(rel_path) DO UPDATE SET
                    project = excluded.project,
                    file_hash = excluded.file_hash,
                    mtime = excluded.mtime,
                    updated_at = excluded.updated_at
                """,
                (rel_path, project, file_hash, mtime, now),
            )

        return {"reused": reused_count, "embedded": embedded_count, "deleted": len(old_ids)}

    def remove_file(self, rel_path: str) -> None:
        with self.db.write() as conn:
            rows = conn.execute(
                "SELECT id FROM rag_chunks WHERE rel_path = ?", (rel_path,)
            ).fetchall()
            ids = [r["id"] for r in rows]
            if ids:
                placeholders = ",".join("?" for _ in ids)
                has_vec = (
                    conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE name = 'rag_chunks_vec'"
                    ).fetchone()
                    is not None
                )
                if has_vec:
                    conn.execute(
                        f"DELETE FROM rag_chunks_vec WHERE chunk_id IN ({placeholders})",
                        ids,
                    )
                conn.execute(
                    f"DELETE FROM rag_chunks WHERE id IN ({placeholders})",
                    ids,
                )
            conn.execute("DELETE FROM notes_index WHERE rel_path = ?", (rel_path,))

    def index_vault(self) -> dict[str, int]:
        notes = self.vault.list_notes()
        current_paths = {n.rel_path for n in notes}

        with self.db.read() as conn:
            indexed_paths = {
                r["rel_path"] for r in conn.execute("SELECT rel_path FROM notes_index").fetchall()
            }

        removed = 0
        for stale in indexed_paths - current_paths:
            self.remove_file(stale)
            removed += 1

        total_embedded = 0
        total_reused = 0
        for note in notes:
            stats = self.index_file(note.rel_path)
            total_embedded += stats["embedded"]
            total_reused += stats["reused"]

        return {
            "notes": len(notes),
            "embedded": total_embedded,
            "reused": total_reused,
            "removed": removed,
        }

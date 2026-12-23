from __future__ import annotations

import re
import struct
from dataclasses import asdict, dataclass

from vroom.db.database import Database
from vroom.rag.embedder import Embedder

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+")


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: int
    rel_path: str
    project: str | None
    heading: str
    start_line: int
    end_line: int
    content: str
    score: float

    def to_dict(self) -> dict:
        return asdict(self)


def _fts_query(query: str) -> str:
    tokens = TOKEN_RE.findall(query)
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"*' for t in tokens[:12])


class HybridRetriever:
    """Hybrid sqlite-vec + FTS5 retriever using Reciprocal Rank Fusion (RRF)."""

    def __init__(self, db: Database, embedder: Embedder | None = None) -> None:
        self.db = db
        self.embedder = embedder

    def retrieve(
        self,
        query: str,
        *,
        scope: str = "all",  # "all" | "project" | "note"
        project: str | None = None,
        rel_path: str | None = None,
        top_k: int = 6,
    ) -> list[RetrievedChunk]:
        q = query.strip()
        if not q:
            return []

        scope_clause = ""
        scope_params: list[object] = []
        if scope == "note" and rel_path:
            scope_clause = "AND c.rel_path = ?"
            scope_params.append(rel_path)
        elif scope == "project" and project:
            scope_clause = "AND c.project = ?"
            scope_params.append(project)

        rrf_scores: dict[int, float] = {}
        chunk_rows: dict[int, dict] = {}
        k_const = 60.0

        # 1. FTS5 keyword retrieval
        fts_q = _fts_query(q)
        with self.db.read() as conn:
            if fts_q:
                try:
                    rows = conn.execute(
                        f"""
                        SELECT c.id, c.rel_path, c.project, c.heading, c.start_line, c.end_line, c.content
                        FROM rag_chunks_fts f
                        JOIN rag_chunks c ON c.id = f.rowid
                        WHERE rag_chunks_fts MATCH ? {scope_clause}
                        ORDER BY bm25(rag_chunks_fts) ASC
                        LIMIT ?
                        """,
                        [fts_q, *scope_params, top_k * 3],
                    ).fetchall()
                    for rank, r in enumerate(rows, start=1):
                        cid = int(r["id"])
                        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k_const + rank)
                        chunk_rows[cid] = dict(r)
                except Exception:
                    pass

            # 2. Vector retrieval via sqlite-vec (if available and embedder configured)
            has_vec = (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name = 'rag_chunks_vec'"
                ).fetchone()
                is not None
            )
            if has_vec and self.embedder is not None and self.embedder.is_configured:
                vecs = self.embedder.embed_texts([q])
                if vecs and vecs[0]:
                    q_blob = struct.pack(f"<{len(vecs[0])}f", *vecs[0])
                    try:
                        v_rows = conn.execute(
                            """
                            SELECT chunk_id, distance
                            FROM rag_chunks_vec
                            WHERE embedding MATCH ? AND k = ?
                            ORDER BY distance ASC
                            """,
                            (q_blob, top_k * 4),
                        ).fetchall()
                        vec_ids = [int(vr["chunk_id"]) for vr in v_rows]
                        if vec_ids:
                            placeholders = ",".join("?" for _ in vec_ids)
                            meta_rows = conn.execute(
                                f"""
                                SELECT c.id, c.rel_path, c.project, c.heading, c.start_line, c.end_line, c.content
                                FROM rag_chunks c
                                WHERE c.id IN ({placeholders}) {scope_clause}
                                """,
                                [*vec_ids, *scope_params],
                            ).fetchall()
                            meta_map = {int(r["id"]): dict(r) for r in meta_rows}
                            rank = 0
                            for cid in vec_ids:
                                if cid not in meta_map:
                                    continue
                                rank += 1
                                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k_const + rank)
                                chunk_rows[cid] = meta_map[cid]
                    except Exception:
                        pass

            # 3. Fallback when scoped to current note and FTS/vec returned nothing: include top chunks of that note
            if not rrf_scores and scope == "note" and rel_path:
                rows = conn.execute(
                    """
                    SELECT id, rel_path, project, heading, start_line, end_line, content
                    FROM rag_chunks
                    WHERE rel_path = ?
                    ORDER BY chunk_index ASC
                    LIMIT ?
                    """,
                    (rel_path, top_k),
                ).fetchall()
                for rank, r in enumerate(rows, start=1):
                    cid = int(r["id"])
                    rrf_scores[cid] = 1.0 / (k_const + rank)
                    chunk_rows[cid] = dict(r)

        ordered = sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
        results: list[RetrievedChunk] = []
        for cid, score in ordered:
            r = chunk_rows[cid]
            results.append(
                RetrievedChunk(
                    chunk_id=cid,
                    rel_path=r["rel_path"],
                    project=r["project"],
                    heading=r["heading"],
                    start_line=int(r["start_line"]),
                    end_line=int(r["end_line"]),
                    content=r["content"],
                    score=score,
                )
            )
        return results

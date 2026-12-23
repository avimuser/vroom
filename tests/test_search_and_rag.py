from __future__ import annotations

import math
from pathlib import Path

from vroom.db.database import Database
from vroom.notes.vault import Vault
from vroom.rag.indexer import IncrementalIndexer
from vroom.rag.retriever import HybridRetriever
from vroom.search.ripgrep import ripgrep_search


class _FakeEmbedder:
    """Deterministic lightweight 8-dim embedder for fast unit testing of incremental RAG."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    @property
    def is_configured(self) -> bool:
        return True

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        out: list[list[float]] = []
        for t in texts:
            vec = [0.0] * 8
            for ch in t.lower():
                vec[ord(ch) % 8] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out

    def stop(self) -> None:
        return


def test_ripgrep_global_search(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    vault.create_note("Architecture", project="Core", content="# Architecture\nUses sqlite-vec and FTS5.\n")
    vault.create_note("Ideas", project=None, content="# Ideas\nMaybe add graph view later.\n")

    matches = ripgrep_search(vault.root, "sqlite-vec")
    assert len(matches) == 1
    assert matches[0].rel_path == "Core/Architecture.md"
    assert matches[0].project == "Core"
    assert matches[0].line_number == 2
    assert matches[0].line_text[matches[0].match_start : matches[0].match_end] == "sqlite-vec"


def test_incremental_rag_reuses_unchanged_chunks_and_scopes(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    db = Database(tmp_path / "vroom.db")
    embedder = _FakeEmbedder()
    indexer = IncrementalIndexer(db, vault, embedder)
    retriever = HybridRetriever(db, embedder)

    n1 = vault.create_note(
        "Design",
        project="Alpha",
        content="# Overview\nLocal-first markdown notes.\n\n# Sync\nPeer-to-peer todo sync with LWW.\n",
    )
    n2 = vault.create_note(
        "Recipes",
        project="Personal",
        content="# Pasta\nBoil water and add salt.\n",
    )

    stats = indexer.index_vault()
    assert stats["notes"] == 2
    assert stats["embedded"] >= 3

    # Re-indexing unchanged file does zero embedding work
    noop = indexer.index_file(n1.rel_path)
    assert noop["embedded"] == 0

    # Edit only the Sync section -> Overview chunk should be REUSED, only Sync re-embedded
    vault.write_note(
        n1.rel_path,
        "# Overview\nLocal-first markdown notes.\n\n# Sync\nUpdated peer-to-peer sync protocol.\n",
    )
    inc = indexer.index_file(n1.rel_path)
    assert inc["reused"] == 1
    assert inc["embedded"] == 1

    # Scoped retrieval
    all_hits = retriever.retrieve("peer-to-peer sync", scope="all")
    assert any(h.rel_path == n1.rel_path for h in all_hits)

    proj_hits = retriever.retrieve("peer-to-peer sync", scope="project", project="Personal")
    assert all(h.project == "Personal" for h in proj_hits)

    note_hits = retriever.retrieve("salt", scope="note", rel_path=n2.rel_path)
    assert len(note_hits) >= 1
    assert all(h.rel_path == n2.rel_path for h in note_hits)

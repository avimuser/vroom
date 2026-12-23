from __future__ import annotations

SCHEMA_VERSION = "1"

BASE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS todos (
    uuid TEXT PRIMARY KEY,
    display_id TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,
    project TEXT,
    source_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_todos_project ON todos(project);
CREATE INDEX IF NOT EXISTS idx_todos_updated_at ON todos(updated_at);
CREATE INDEX IF NOT EXISTS idx_todos_deleted_at ON todos(deleted_at);

CREATE TABLE IF NOT EXISTS sync_meta (
    peer_url TEXT PRIMARY KEY,
    last_sync_at TEXT,
    last_status TEXT,
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS notes_index (
    rel_path TEXT PRIMARY KEY,
    project TEXT,
    file_hash TEXT NOT NULL,
    mtime REAL NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rag_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rel_path TEXT NOT NULL,
    project TEXT,
    heading TEXT NOT NULL DEFAULT '',
    chunk_index INTEGER NOT NULL,
    start_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    content TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_rag_chunks_rel_path ON rag_chunks(rel_path);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_project ON rag_chunks(project);
CREATE INDEX IF NOT EXISTS idx_rag_chunks_hash ON rag_chunks(content_hash);

CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
    content,
    heading,
    rel_path,
    content='rag_chunks',
    content_rowid='id',
    tokenize='porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS rag_chunks_ai AFTER INSERT ON rag_chunks BEGIN
    INSERT INTO rag_chunks_fts(rowid, content, heading, rel_path)
    VALUES (new.id, new.content, new.heading, new.rel_path);
END;

CREATE TRIGGER IF NOT EXISTS rag_chunks_ad AFTER DELETE ON rag_chunks BEGIN
    INSERT INTO rag_chunks_fts(rag_chunks_fts, rowid, content, heading, rel_path)
    VALUES ('delete', old.id, old.content, old.heading, old.rel_path);
END;

CREATE TRIGGER IF NOT EXISTS rag_chunks_au AFTER UPDATE ON rag_chunks BEGIN
    INSERT INTO rag_chunks_fts(rag_chunks_fts, rowid, content, heading, rel_path)
    VALUES ('delete', old.id, old.content, old.heading, old.rel_path);
    INSERT INTO rag_chunks_fts(rowid, content, heading, rel_path)
    VALUES (new.id, new.content, new.heading, new.rel_path);
END;

CREATE TABLE IF NOT EXISTS speaker_labels (
    audio_rel_path TEXT NOT NULL,
    speaker_key TEXT NOT NULL,
    display_name TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (audio_rel_path, speaker_key)
);
"""

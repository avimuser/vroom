# Architecture & Unified SQLite Schema

## Overview

`vroom` is structured into three clean layers:

1. **Pure-Python Domain Services (`db/`, `notes/`, `todos/`, `search/`, `rag/`, `llm/`, `voice/`)**
   - Framework-agnostic, unit-testable without Qt, thread-safe.
2. **Qt Bridge / ViewModels (`bridge/`, `theme.py`)**
   - Thin `QObject` adapters exposing `@Property`, `@Slot`, and `Signal` interfaces to QML.
   - Dispatches all blocking I/O and inference work to background worker threads.
3. **Material You QML UI (`qml/`)**
   - GPU-accelerated Qt Quick (`QtQuick.Controls` Basic style + custom M3 components) inspired by DankMaterialShell: dynamic tonal palettes, surface container elevation layers, generous corner radii, clean typography, and smooth transitions.

---

## Unified SQLite Database

All structured data is stored in a single SQLite file (default: `<vault>/.vroom.db`, configurable in Settings) with `journal_mode=WAL` and `foreign_keys=ON`.

### Tables

| Table | Purpose |
| :--- | :--- |
| `app_meta` | Key/value metadata (`schema_version`, `next_todo_seq`, `embedding_dim`, `embedding_model`, `device_id`) |
| `todos` | Canonical todo items (`uuid`, `display_id`, `title`, `completed`, `project`, `source_note`, `created_at`, `updated_at`, `deleted_at`) |
| `sync_meta` | Per-peer sync status (`peer_url`, `last_sync_at`, `last_status`, `last_error`) |
| `notes_index` | Tracked `.md` files (`rel_path`, `project`, `file_hash`, `mtime`, `updated_at`) for incremental indexing |
| `rag_chunks` | Heading/paragraph chunks (`id`, `rel_path`, `project`, `heading`, `chunk_index`, `start_line`, `end_line`, `content`, `content_hash`, `updated_at`) |
| `rag_chunks_fts` | `FTS5` virtual table (`content`, `heading`, `rel_path`) synced automatically via triggers |
| `rag_chunks_vec` | `sqlite-vec` `vec0` virtual table (`chunk_id`, `embedding float[D]`) |
| `speaker_labels` | Per-audio-file speaker renames (`audio_rel_path`, `speaker_key`, `display_name`, `updated_at`) |

---

## Threading & Responsiveness Model

- **UI Thread (Qt Main Thread):** QML rendering, editor typing, theme updates, reading lightweight in-memory snapshots.
- **File Watcher Thread (`watchdog`):** Debounces rapid saves (400 ms) and queues affected note paths to the incremental RAG indexer.
- **RAG Indexer Worker:** Computes file SHA-256 → skips unchanged files → chunks by heading/paragraph → hashes each chunk → re-embeds **only changed chunks** → updates `rag_chunks`, `rag_chunks_fts`, and `rag_chunks_vec` atomically.
- **LLM & Embedding Workers:** Communicate with local `llama-server` subprocesses over `127.0.0.1` via `httpx` streaming SSE.
- **Search Worker:** Spawns `rg --json` asynchronously and cancels stale in-flight searches when the query changes.
- **Voice Worker:** Captures audio via `sounddevice` InputStream callback; runs Silero VAD + Qwen3-ASR + Nemotron-3-Diarization on a background thread on demand.
- **Sync Server Thread:** Daemon `ThreadingHTTPServer` serving `/api/v1/health` and `/api/v1/todos/sync`.

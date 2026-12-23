# AGENTS.md — Developer & AI Agent Guide for `vroom`

This file documents the architectural invariants, module boundaries, conventions, and verification commands for working on `vroom`.

## 1. Environment & Commands

- **Package manager:** `uv` (never use bare `pip` or global `python`).
- **Run app:** `uv run vroom`
- **Run tests:** `uv run pytest`
- **Run headless Qt/QML smoke tests:** `QT_QPA_PLATFORM=offscreen uv run pytest`
- **Build Nuitka binary:** `uv run python scripts/build_nuitka.py` (add `--standalone` for fast non-onefile dev builds)
- **External binaries expected in `PATH` (or overridden in Settings):** `rg` (ripgrep), `llama-server` (`llama.cpp`), `ffmpeg` (optional audio format conversion), `hf` (optional Hugging Face model downloads into `models/`).

## 2. Core Architectural Invariants

1. **Plain-Text First:**
   - Notes are plain `.md` files in the user's vault folder.
   - Projects are top-level subfolders of the vault. Root `.md` files belong to **No Project** (`project = None`).
   - Inline `@TODO` references use the exact format:
     `@TODO[id:T-101](Todo title)`
   - Inline voice recordings and transcripts live inside a delimited Markdown block:
     ```markdown
     <!-- vroom:voice file="<filename>.wav" -->
     🎙️ [<filename>.wav](<filename>.wav)

     > **[00:00 – 00:05] Alice:** Transcript line.
     <!-- /vroom:voice -->
     ```
2. **Single Unified SQLite Database:**
   - All structured/indexed state (`todos`, `sync_meta`, `notes_index`, `rag_chunks`, `rag_chunks_fts`, `rag_chunks_vec`, `speaker_labels`, `app_meta`) lives in **one** SQLite database configured in Settings (WAL mode, `busy_timeout = 5000`).
   - Always use `Database` in `src/vroom/db/database.py` so `sqlite-vec` is loaded consistently and write locks are serialized safely across background workers.
3. **Never Block the Qt UI Thread:**
   - All heavy work (RAG chunking/embedding, `llama-server` startup & SSE streaming, `rg` search, audio recording, Silero VAD, ASR/diarization, P2P sync HTTP requests) must run on worker threads (`QThreadPool` / `threading.Thread`) and communicate results back to QML via Qt `Signal`s.
4. **Peer-to-Peer Sync Scope:**
   - Sync exchanges **todos only** (`uuid`, `display_id`, `title`, `completed`, `project`, `created_at`, `updated_at`, `deleted_at`). Never sync notes, audio, or RAG embeddings.
   - Merge uses deterministic Last-Write-Wins on ISO-8601 UTC `updated_at` with soft-delete tombstones (`deleted_at`).
5. **Models & Vault Outside the Binary:**
   - `models/` and the user's notes vault are external runtime assets. Never embed `.gguf` files into Nuitka builds.
   - Resolve bundled QML resources relative to `Path(__file__).resolve().parent / "qml"` so both `uv run` and Nuitka `--onefile` find them reliably.

## 3. Directory Map

- `src/vroom/config.py` — Typed settings dataclass + JSON persistence (`~/.config/vroom/settings.json`).
- `src/vroom/theme.py` — Material You (M3) HCT-inspired tonal palette generator exposed to QML.
- `src/vroom/db/` — Unified SQLite schema (`schema.py`) and connection manager (`database.py`).
- `src/vroom/notes/` — Vault filesystem operations (`vault.py`), debounced `watchdog` watcher (`watcher.py`), `@TODO` & voice-block parser/writer (`syntax.py`).
- `src/vroom/todos/` — SQLite todo service (`service.py`), P2P sync HTTP server (`sync_server.py`), and sync client (`sync_client.py`).
- `src/vroom/search/` — Async `rg --json` global search (`ripgrep.py`).
- `src/vroom/rag/` — Incremental chunker (`chunker.py`), embedder (`embedder.py`), background indexer (`indexer.py`), hybrid `sqlite-vec` + `FTS5` retriever (`retriever.py`).
- `src/vroom/llm/` — `llama-server` process manager (`server_manager.py`) and streaming RAG chat service (`chat_service.py`).
- `src/vroom/voice/` — `sounddevice` recorder (`recorder.py`), Silero VAD ONNX (`vad.py`), Qwen3-ASR runner (`asr.py`), Nemotron Sortformer v3 GGUF diarizer (`diarizer.py`), pipeline coordinator (`pipeline.py`).
- `src/vroom/bridge/` — Qt `QObject` ViewModels exposed to QML.
- `src/vroom/qml/` — Material 3 QML UI (`Main.qml`, `theme/Theme.qml`, `components/`, `views/`).
- `scripts/build_nuitka.py` — Repeatable Nuitka build script.
- `docs/` — Architecture, model/voice pipeline, todo sync, and packaging documentation.

## 4. Coding & UI Conventions

- Use Python 3.12+ type annotations and dataclasses.
- Keep Qt/QML bridge methods clean: expose JSON-serializable lists/dicts or `QAbstractListModel` subclasses, emit fine-grained signals, and keep business logic in pure Python services (so `pytest` tests run without requiring a GUI display).
- In QML, never hardcode hex colors — always bind to `Theme.*` Material 3 tokens (`surface`, `surfaceContainerLow`, `surfaceContainer`, `surfaceContainerHigh`, `primary`, `onPrimary`, `primaryContainer`, `onSurface`, `onSurfaceVariant`, `outlineVariant`, etc.) so seed-color changes and Light/Dark mode switch instantaneously across the entire app.

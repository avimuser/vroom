# vroom

**vroom** is a local-first AI notes and todo desktop application built with Python (`uv`), PySide6 / Qt Quick (QML) with a Material You (Material 3) interface inspired by DankMaterialShell, a single unified SQLite database (`sqlite-vec` + `FTS5`), ripgrep-fast search, local RAG + AI chat via `llama.cpp`, local voice recording with Silero VAD + GGUF transcription/diarization, optional peer-to-peer todo sync, and single-executable Nuitka packaging.

## Features

- **Plain-Text Notes & Projects:** Markdown (`.md`) files in your vault directory; subfolders are projects. Auto-save + live filesystem watching.
- **Material You (Material 3) UI:** Dynamic tonal palette generated from a user-chosen seed color, surface container elevation layers, smooth transitions, and Light/Dark mode.
- **Unified SQLite Database:** Todos, sync metadata, incremental RAG chunks + `sqlite-vec` vectors + `FTS5` full-text index, note content hashes, and speaker label mappings in one `.db` file.
- **Inline `@TODO` System & P2P Sync:** Type `@TODO(` in any note for live SQLite autocomplete or quick todo creation (`@TODO[id:T-101](Title)`). Dedicated Todo Manager view + optional peer-to-peer **Sync Now** over HTTP with last-write-wins merge.
- **Ripgrep-Fast Global Search:** Instant full-text search via `rg --json` with highlighted snippets and jump-to-line.
- **Local AI & Live-Updating RAG:** Powered by `llama-server` (`llama.cpp`) with incremental chunk hashing so only edited chunks are re-embedded. Toggleable chat panel with **All Notes / Current Project / Current Note** scope and clickable source citations.
- **Local Voice Notes & Speaker-Labeled Transcripts:** Record directly inside a note (co-located `.wav`), segment with Silero VAD (ONNX), transcribe with `Qwen3-ASR-1.7B-Q8_0.gguf`, diarize with `Nemotron-3-Diarization.q8_0.gguf`, rename speakers, and save transcripts inline in the Markdown note.

## System Dependencies (Arch Linux)

PySide6 bundles Qt6 itself inside the `uv` virtual environment, so only system runtime libraries, external CLI tools, and Nuitka build tools are needed:

```bash
# Core runtime (Qt6 X11/Wayland, audio recording, search, local LLM)
sudo pacman -S --needed \
  uv ripgrep ffmpeg llama.cpp \
  portaudio libsndfile \
  xcb-util-cursor libxkbcommon-x11 libegl mesa

# Required only for Nuitka single-executable packaging
sudo pacman -S --needed gcc patchelf ccache
```

## Quickstart

```bash
# Install dependencies
uv sync

# Run the desktop app
uv run vroom

# Run tests
uv run pytest

# Build single-executable binary with Nuitka
uv run python scripts/build_nuitka.py
```

## Documentation

- [Architecture & SQLite Schema](docs/architecture.md)
- [Local Models, RAG & Voice Pipeline](docs/models-and-voice.md)
- [Inline Todos & Peer-to-Peer Sync](docs/todo-sync.md)
- [Nuitka Packaging](docs/packaging.md)
- [Agent & Contributor Guide](AGENTS.md)

# Local Models, RAG & Voice Pipeline

All model files live outside the packaged executable (default directory: `models/`) and each model has its own path + runtime settings in the Settings page.

---

## 1. Local Chat LLM (`llama.cpp`)

- **Provided models:**
  - `models/LFM2.5-8B-A1B-Q4_K_M.gguf` (default fast local LLM)
  - `models/LFM2.5-24B-A2B-Q4_K_M.gguf` (higher-capability local LLM)
- **Execution:** `vroom` manages a local `llama-server` subprocess bound to `127.0.0.1` with configurable:
  - Model path
  - GPU layers (`-ngl`)
  - Context size (`-c`)
  - CPU threads (`-t`)
- **Streaming:** Chat completions stream via OpenAI-compatible `POST /v1/chat/completions` (`stream: true`).
- **Context Scoping:** The Chatbot panel supports three retrieval scopes:
  - **All Notes**
  - **Current Project**
  - **Current Note**
  Retrieved chunks are injected into the system prompt with `[1]`, `[2]`, … citation tags rendered as clickable source chips that jump straight to the matching note and line.

---

## 2. Live-Updating Hybrid RAG

- **Chunking:** Markdown notes are split by headings (`#`, `##`, `###`, …) and paragraphs (target ~800 chars, overlap ~100 chars), recording `heading`, `start_line`, `end_line`, and `SHA-256(content)`.
- **Incremental Updates:** On save or file-watcher change (debounced), only chunks whose `content_hash` is new are sent to the embedding backend; removed chunks are deleted from `rag_chunks`, `rag_chunks_fts`, and `rag_chunks_vec`.
- **Embedding Backends:**
  - **GGUF via `llama-server --embeddings`** (when an embedding GGUF model path is configured in Settings), or
  - **FTS5-only graceful fallback** if no embedding model is configured.
- **Hybrid Retrieval:** Combines `sqlite-vec` cosine/L2 similarity and `FTS5` BM25 scores via **Reciprocal Rank Fusion (RRF)**.

---

## 3. Local Voice Recording, Silero VAD, ASR & Diarization

### Recording
- Recorded inside the active note via `sounddevice` as 16 kHz, mono, 16-bit PCM `.wav`.
- Saved in the **exact same folder as the note** (`<note_stem>_voice_<YYYYMMDD_HHMMSS>.wav`).

### Transcription & Diarization Pipeline
1. **Silero VAD (`models/silero_vad.onnx`):**
   - Runs via `onnxruntime` on CPU using configurable speech probability threshold (default `0.5`).
   - Splits the `.wav` into clean speech intervals `(start_s, end_s)`.
2. **ASR (`models/Qwen3-ASR-1.7B-Q8_0.gguf`):**
   - `Qwen3-ASR-1.7B-Q8_0.gguf` (`qwen3vl` architecture) is invoked via `llama-server` / `llama-mtmd-cli` when paired with its audio `mmproj` GGUF file (configurable in Settings), or via a user-configured external ASR CLI.
3. **Speaker Diarization (`models/Nemotron-3-Diarization.q8_0.gguf`):**
   - Self-contained NVIDIA **Sortformer v3** GGUF (`general.architecture = sortformer`, 8 speakers max, 10 ms/80 ms frame activity probabilities).
   - Runs either via an optional external Sortformer CLI or `vroom`'s built-in NumPy Sortformer v3 GGUF inference engine.
4. **Alignment & Speaker Renaming:**
   - VAD speech intervals, ASR text, and Sortformer speaker probabilities are aligned by timestamp overlap.
   - Speaker labels (`Speaker 1`, `Speaker 2`, …) can be renamed per recording (stored in `speaker_labels` in SQLite) and immediately updated in the note's inline `vroom:voice` block.

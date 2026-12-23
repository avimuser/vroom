# Nuitka Single-Executable Packaging

`vroom` includes a repeatable Nuitka build script (`scripts/build_nuitka.py`) that compiles the Python application, PySide6/Qt Quick plugins, QML files, and `sqlite-vec` extension into a single deployable executable while keeping `models/` and the user's notes vault outside the binary.

## Build Commands

```bash
# Single-file executable (dist/vroom)
uv run python scripts/build_nuitka.py

# Faster standalone directory build for local testing (dist/vroom.dist/)
uv run python scripts/build_nuitka.py --standalone
```

## What Is Bundled vs. External

- **Bundled inside the executable:**
  - Python runtime + compiled `vroom` package
  - PySide6 Qt Core/Gui/Quick/Qml/Multimedia plugins
  - `src/vroom/qml/` UI files
  - `sqlite_vec` shared extension
  - `onnxruntime`, `sounddevice`, `soundfile`, `watchdog`, `httpx`, `numpy`
- **Kept external:**
  - `models/` GGUF & ONNX model weights (configured via Settings)
  - User's notes vault directory & unified SQLite `.db` file
  - External CLI tools (`rg`, `llama-server`) resolved from `PATH` or Settings paths

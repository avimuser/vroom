from __future__ import annotations

import atexit
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Protocol

import httpx


class Embedder(Protocol):
    @property
    def is_configured(self) -> bool: ...

    def embed_texts(self, texts: list[str]) -> list[list[float]] | None: ...

    def stop(self) -> None: ...


class LlamaServerEmbedder:
    """Manages a lightweight `llama-server --embeddings` subprocess for local RAG vectors."""

    def __init__(
        self,
        *,
        server_bin: str = "llama-server",
        model_path: str = "",
        port: int = 18081,
        gpu_layers: int = 99,
        threads: int = 4,
    ) -> None:
        self.server_bin = server_bin
        self.model_path = model_path
        self.port = port
        self.gpu_layers = gpu_layers
        self.threads = threads
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._active_key: tuple[str, int, int, int] | None = None
        atexit.register(self.stop)

    @property
    def is_configured(self) -> bool:
        return bool(self.model_path and Path(self.model_path).expanduser().is_file())

    def reconfigure(
        self,
        *,
        server_bin: str,
        model_path: str,
        port: int,
        gpu_layers: int,
        threads: int,
    ) -> None:
        new_key = (model_path, port, gpu_layers, threads)
        with self._lock:
            self.server_bin = server_bin
            self.model_path = model_path
            self.port = port
            self.gpu_layers = gpu_layers
            self.threads = threads
            if self._active_key != new_key:
                self._stop_locked()

    def _ensure_running_locked(self) -> bool:
        if not self.is_configured:
            return False
        key = (self.model_path, self.port, self.gpu_layers, self.threads)
        if self._proc is not None and self._proc.poll() is None and self._active_key == key:
            return True
        self._stop_locked()

        binary = shutil.which(self.server_bin) or self.server_bin
        if not shutil.which(binary) and not Path(binary).is_file():
            return False

        cmd = [
            binary,
            "-m",
            str(Path(self.model_path).expanduser().resolve()),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--embeddings",
            "-ngl",
            str(self.gpu_layers),
            "-t",
            str(self.threads),
            "-c",
            "2048",
            "--log-disable",
        ]
        try:
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            self._proc = None
            return False

        self._active_key = key
        # Wait up to 20s for health
        deadline = time.monotonic() + 20.0
        url = f"http://127.0.0.1:{self.port}/health"
        with httpx.Client(timeout=2.0) as client:
            while time.monotonic() < deadline:
                if self._proc.poll() is not None:
                    self._proc = None
                    return False
                try:
                    r = client.get(url)
                    if r.status_code == 200 and r.json().get("status") == "ok":
                        return True
                except Exception:
                    pass
                time.sleep(0.25)
        self._stop_locked()
        return False

    def embed_texts(self, texts: list[str]) -> list[list[float]] | None:
        if not texts:
            return []
        with self._lock:
            if not self._ensure_running_locked():
                return None
            port = self.port

        url = f"http://127.0.0.1:{port}/v1/embeddings"
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(url, json={"input": texts})
                resp.raise_for_status()
                payload = resp.json()
            data = payload.get("data", [])
            data.sort(key=lambda item: item.get("index", 0))
            vectors = [item["embedding"] for item in data]
            if len(vectors) != len(texts):
                return None
            return vectors
        except Exception:
            return None

    def _stop_locked(self) -> None:
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
            self._active_key = None

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

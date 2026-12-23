from __future__ import annotations

import atexit
import shutil
import subprocess
import threading
import time
from pathlib import Path


class LlamaServerManager:
    """Manages a local `llama-server` subprocess for LLM inference."""

    def __init__(
        self,
        *,
        server_bin: str = "llama-server",
        model_path: str = "",
        port: int = 18080,
        gpu_layers: int = 99,
        ctx_size: int = 8192,
        threads: int = 8,
    ) -> None:
        self.server_bin = server_bin
        self.model_path = model_path
        self.port = port
        self.gpu_layers = gpu_layers
        self.ctx_size = ctx_size
        self.threads = threads
        self._proc: subprocess.Popen | None = None
        self._active_key: tuple[str, int, int, int, int] | None = None
        self._lock = threading.Lock()
        atexit.register(self.stop)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def reconfigure(
        self,
        *,
        server_bin: str,
        model_path: str,
        port: int,
        gpu_layers: int,
        ctx_size: int,
        threads: int,
    ) -> None:
        new_key = (model_path, port, gpu_layers, ctx_size, threads)
        with self._lock:
            self.server_bin = server_bin
            self.model_path = model_path
            self.port = port
            self.gpu_layers = gpu_layers
            self.ctx_size = ctx_size
            self.threads = threads
            if self._active_key != new_key:
                self._stop_locked()

    def ensure_running(self, timeout_s: float = 45.0) -> tuple[bool, str]:
        with self._lock:
            if not self.model_path or not Path(self.model_path).expanduser().is_file():
                return False, f"LLM model not found: {self.model_path or '(not set)'}"

            key = (self.model_path, self.port, self.gpu_layers, self.ctx_size, self.threads)
            if self._proc is not None and self._proc.poll() is None and self._active_key == key:
                return True, "Ready"

            self._stop_locked()
            binary = shutil.which(self.server_bin) or self.server_bin
            if not shutil.which(binary) and not Path(binary).is_file():
                return False, f"llama-server binary not found: {self.server_bin}"

            cmd = [
                binary,
                "-m",
                str(Path(self.model_path).expanduser().resolve()),
                "--host",
                "127.0.0.1",
                "--port",
                str(self.port),
                "-ngl",
                str(self.gpu_layers),
                "-c",
                str(self.ctx_size),
                "-t",
                str(self.threads),
                "--log-disable",
            ]
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                )
            except OSError as exc:
                self._proc = None
                return False, f"Failed to launch llama-server: {exc}"

            self._active_key = key

        # Wait outside lock? No, keep startup serialized so concurrent chats don't double-spawn
        import httpx

        deadline = time.monotonic() + timeout_s
        health_url = f"{self.base_url}/health"
        with httpx.Client(timeout=2.0) as client:
            while time.monotonic() < deadline:
                with self._lock:
                    proc = self._proc
                if proc is None or proc.poll() is not None:
                    err = ""
                    if proc and proc.stderr:
                        err = proc.stderr.read().strip()[-300:]
                    return False, f"llama-server exited unexpectedly. {err}".strip()
                try:
                    resp = client.get(health_url)
                    if resp.status_code == 200 and resp.json().get("status") == "ok":
                        return True, "Ready"
                except Exception:
                    pass
                time.sleep(0.3)

        self.stop()
        return False, "Timed out waiting for llama-server to load model"

    def _stop_locked(self) -> None:
        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=4.0)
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

from __future__ import annotations

import base64
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx
import numpy as np
import soundfile as sf


class Qwen3ASRRunner:
    """Local ASR transcription runner supporting Qwen3-ASR-1.7B-Q8_0.gguf via llama.cpp or custom CLI."""

    def __init__(
        self,
        *,
        model_path: str,
        mmproj_path: str = "",
        backend: str = "llama-server",  # llama-server | llama-mtmd-cli | custom
        custom_cmd: str = "",
        server_bin: str = "llama-server",
        gpu_layers: int = 99,
        threads: int = 8,
        language: str = "en",
        port: int = 18082,
    ) -> None:
        self.model_path = model_path
        self.mmproj_path = mmproj_path
        self.backend = backend
        self.custom_cmd = custom_cmd
        self.server_bin = server_bin
        self.gpu_layers = gpu_layers
        self.threads = threads
        self.language = language
        self.port = port

    def transcribe_segment(self, audio_16k: np.ndarray) -> str:
        """Transcribe a single 16 kHz mono float32 speech segment."""
        if len(audio_16k) == 0:
            return ""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            wav_path = Path(tmp.name)
        try:
            sf.write(str(wav_path), np.clip(audio_16k, -1.0, 1.0), 16000, subtype="PCM_16")
            return self.transcribe_wav(wav_path)
        finally:
            try:
                wav_path.unlink(missing_ok=True)
            except OSError:
                pass

    def transcribe_wav(self, wav_path: str | Path) -> str:
        wav = Path(wav_path).expanduser().resolve()
        if not wav.is_file():
            raise FileNotFoundError(f"Audio file not found: {wav}")

        if self.backend == "custom" and self.custom_cmd.strip():
            return self._run_custom(wav)

        model = Path(self.model_path).expanduser().resolve()
        if not model.is_file():
            raise FileNotFoundError(f"ASR model not found: {self.model_path}")

        mmproj = self._resolve_mmproj(model)
        if mmproj is None:
            raise RuntimeError(
                "Qwen3-ASR-1.7B-Q8_0.gguf contains the text decoder only and requires its companion "
                "audio mmproj GGUF file in Settings (or configure a custom ASR CLI command)."
            )

        if self.backend == "llama-mtmd-cli":
            return self._run_mtmd_cli(model, mmproj, wav)
        return self._run_llama_server_once(model, mmproj, wav)

    def _resolve_mmproj(self, model: Path) -> Path | None:
        if self.mmproj_path.strip():
            p = Path(self.mmproj_path).expanduser().resolve()
            if p.is_file():
                return p
        # Auto-discover mmproj next to ASR model if present
        for candidate in sorted(model.parent.glob("*mmproj*qwen*asr*.gguf")):
            return candidate
        for candidate in sorted(model.parent.glob("*Qwen3-ASR*mmproj*.gguf")):
            return candidate
        return None

    def _run_custom(self, wav: Path) -> str:
        rendered = self.custom_cmd.format(
            model=str(Path(self.model_path).expanduser()),
            audio=str(wav),
            language=self.language,
        )
        args = shlex.split(rendered)
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=120.0,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Custom ASR failed: {proc.stderr.strip()[-300:]}")
        return proc.stdout.strip()

    def _run_mtmd_cli(self, model: Path, mmproj: Path, wav: Path) -> str:
        binary = shutil.which("llama-mtmd-cli") or "llama-mtmd-cli"
        prompt = f"Transcribe the speech in {self.language}. Output only the transcript text."
        cmd = [
            binary,
            "-m",
            str(model),
            "--mmproj",
            str(mmproj),
            "--audio",
            str(wav),
            "-ngl",
            str(self.gpu_layers),
            "-t",
            str(self.threads),
            "-p",
            prompt,
            "--temp",
            "0.0",
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120.0,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"llama-mtmd-cli failed: {proc.stderr.strip()[-300:]}")
        return proc.stdout.strip()

    def _run_llama_server_once(self, model: Path, mmproj: Path, wav: Path) -> str:
        import time

        binary = shutil.which(self.server_bin) or self.server_bin
        cmd = [
            binary,
            "-m",
            str(model),
            "--mmproj",
            str(mmproj),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "-ngl",
            str(self.gpu_layers),
            "-t",
            str(self.threads),
            "-c",
            "4096",
            "--log-disable",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        try:
            base = f"http://127.0.0.1:{self.port}"
            deadline = time.monotonic() + 30.0
            with httpx.Client(timeout=5.0) as client:
                ready = False
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        err = proc.stderr.read().strip()[-300:] if proc.stderr else ""
                        raise RuntimeError(f"ASR llama-server exited: {err}")
                    try:
                        r = client.get(f"{base}/health")
                        if r.status_code == 200 and r.json().get("status") == "ok":
                            ready = True
                            break
                    except Exception:
                        pass
                    time.sleep(0.25)
                if not ready:
                    raise RuntimeError("Timed out starting ASR llama-server")

                audio_b64 = base64.b64encode(wav.read_bytes()).decode("ascii")
                payload = {
                    "temperature": 0.0,
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "text",
                                    "text": f"Transcribe this audio ({self.language}). Output only the spoken words.",
                                },
                                {
                                    "type": "input_audio",
                                    "input_audio": {"data": audio_b64, "format": "wav"},
                                },
                            ],
                        }
                    ],
                }
                resp = client.post(f"{base}/v1/chat/completions", json=payload, timeout=120.0)
                resp.raise_for_status()
                data = resp.json()
                return str(data["choices"][0]["message"]["content"]).strip()
        finally:
            try:
                proc.terminate()
                proc.wait(timeout=3.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

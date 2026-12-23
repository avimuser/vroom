from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def default_models_dir() -> Path:
    """Resolve the default local models/ directory next to the project or executable."""
    env_dir = os.environ.get("VROOM_MODELS_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    cwd_models = Path.cwd() / "models"
    if cwd_models.is_dir():
        return cwd_models.resolve()
    # Fallback relative to source tree
    src_root = Path(__file__).resolve().parents[2] / "models"
    if src_root.is_dir():
        return src_root.resolve()
    return cwd_models.resolve()


def default_config_path() -> Path:
    env_path = os.environ.get("VROOM_CONFIG_PATH")
    if env_path:
        return Path(env_path).expanduser().resolve()
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "vroom" / "settings.json"


def _default_model_file(filename: str) -> str:
    return str(default_models_dir() / filename)


@dataclass
class AppConfig:
    # General & Storage
    vault_path: str = ""
    db_path: str = ""

    # LLM (llama.cpp)
    llm_model_path: str = ""
    llama_server_bin: str = "llama-server"
    llm_gpu_layers: int = 99
    llm_ctx_size: int = 8192
    llm_threads: int = 8
    llm_port: int = 18080
    llm_temperature: float = 0.2

    # ASR / Transcription (Qwen3-ASR)
    asr_model_path: str = ""
    asr_mmproj_path: str = ""
    asr_backend: str = "llama-server"  # llama-server | llama-mtmd-cli | custom
    asr_custom_cmd: str = ""
    asr_gpu_layers: int = 99
    asr_threads: int = 8
    asr_language: str = "en"
    asr_port: int = 18082

    # Speaker Diarization (Nemotron-3-Diarization Sortformer v3)
    diar_model_path: str = ""
    diar_backend: str = "builtin"  # builtin | custom
    diar_custom_cmd: str = ""
    diar_threshold: float = 0.5
    diar_threads: int = 4

    # Embeddings (RAG)
    embed_model_path: str = ""
    embed_gpu_layers: int = 99
    embed_threads: int = 4
    embed_port: int = 18081

    # Voice / Silero VAD
    vad_model_path: str = ""
    vad_threshold: float = 0.5
    vad_min_speech_ms: int = 250
    vad_min_silence_ms: int = 300
    mic_device: str = ""

    # Peer-to-Peer Todo Sync
    sync_enabled: bool = True
    sync_port: int = 8765
    sync_peer_url: str = ""
    sync_token: str = ""

    # Appearance (Material You)
    seed_color: str = "#6750A4"
    dark_mode: bool = True

    def __post_init__(self) -> None:
        if not self.vault_path:
            self.vault_path = str((Path.home() / "vroom-notes").resolve())
        if not self.db_path:
            self.db_path = str(Path(self.vault_path) / ".vroom.db")
        if not self.llm_model_path:
            self.llm_model_path = _default_model_file("LFM2.5-8B-A1B-Q4_K_M.gguf")
        if not self.asr_model_path:
            self.asr_model_path = _default_model_file("Qwen3-ASR-1.7B-Q8_0.gguf")
        if not self.diar_model_path:
            self.diar_model_path = _default_model_file("Nemotron-3-Diarization.q8_0.gguf")
        if not self.vad_model_path:
            self.vad_model_path = _default_model_file("silero_vad.onnx")
        if not self.embed_model_path:
            # Auto-pick a local embedding GGUF if present in models/
            mdir = default_models_dir()
            for candidate in (
                "nomic-embed-text-v1.5.Q4_K_M.gguf",
                "bge-small-en-v1.5-q8_0.gguf",
                "all-MiniLM-L6-v2.Q8_0.gguf",
            ):
                p = mdir / candidate
                if p.exists():
                    self.embed_model_path = str(p)
                    break

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppConfig":
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def save(self, path: Path | None = None) -> Path:
        target = path or default_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        tmp.replace(target)
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        target = path or default_config_path()
        if target.exists():
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return cls.from_dict(data)
            except (OSError, json.JSONDecodeError):
                pass
        cfg = cls()
        return cfg

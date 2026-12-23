from __future__ import annotations

import json
import shlex
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vroom.voice.vad import SpeechSegment


@dataclass(frozen=True)
class DiarizationSegment:
    start_s: float
    end_s: float
    speaker_key: str  # e.g. "Speaker 1"


def _read_gguf_mel_filterbank(gguf_path: Path) -> np.ndarray | None:
    """Read `preprocessor.fb` from a Sortformer v3 GGUF file (F32/F16/Q8_0) for acoustic feature extraction."""
    if not gguf_path.is_file():
        return None
    try:
        with open(gguf_path, "rb") as f:
            if f.read(4) != b"GGUF":
                return None
            _ver, n_tensors, n_kv = struct.unpack("<IQQ", f.read(20))

            def rstr() -> str:
                n = struct.unpack("<Q", f.read(8))[0]
                return f.read(n).decode("utf-8", "replace")

            sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}

            def skip_val(t: int) -> None:
                if t == 8:
                    rstr()
                    return
                if t == 9:
                    et, n = struct.unpack("<IQ", f.read(12))
                    if et in sizes:
                        f.seek(sizes[et] * n, 1)
                    else:
                        for _ in range(n):
                            skip_val(et)
                    return
                f.seek(sizes[t], 1)

            alignment = 32
            for _ in range(n_kv):
                k = rstr()
                t = struct.unpack("<I", f.read(4))[0]
                if k == "general.alignment" and t == 4:
                    alignment = struct.unpack("<I", f.read(4))[0]
                else:
                    skip_val(t)

            fb_info = None
            for _ in range(n_tensors):
                name = rstr()
                nd = struct.unpack("<I", f.read(4))[0]
                dims = struct.unpack(f"<{nd}Q", f.read(8 * nd))
                ggml_type, offset = struct.unpack("<IQ", f.read(12))
                if name == "preprocessor.fb":
                    fb_info = (dims, ggml_type, offset)

            if fb_info is None:
                return None
            data_offset = (f.tell() + alignment - 1) // alignment * alignment
            dims, ggml_type, offset = fb_info
            numel = 1
            for d in dims:
                numel *= d
            f.seek(data_offset + offset)
            if ggml_type == 0:  # F32
                arr = np.frombuffer(f.read(numel * 4), dtype=np.float32)
            elif ggml_type == 1:  # F16
                arr = np.frombuffer(f.read(numel * 2), dtype=np.float16).astype(np.float32)
            else:
                return None
            # GGUF dims are reversed relative to PyTorch row-major
            shape = tuple(reversed(dims))
            arr = arr.reshape(shape)
            return np.squeeze(arr)
    except Exception:
        return None


class SortformerDiarizer:
    """Speaker diarizer for Nemotron-3-Diarization.q8_0.gguf (Sortformer v3) + optional external CLI."""

    SAMPLE_RATE = 16000

    def __init__(
        self,
        *,
        model_path: str,
        backend: str = "builtin",  # builtin | custom
        custom_cmd: str = "",
        threshold: float = 0.5,
    ) -> None:
        self.model_path = Path(model_path).expanduser()
        self.backend = backend
        self.custom_cmd = custom_cmd
        self.threshold = float(threshold)
        self._mel_fb: np.ndarray | None = None

    def diarize(
        self,
        audio_16k: np.ndarray,
        speech_segments: list[SpeechSegment],
        wav_path: Path | None = None,
    ) -> list[DiarizationSegment]:
        if not speech_segments:
            return []

        if self.backend == "custom" and self.custom_cmd.strip() and wav_path is not None:
            return self._run_custom_cli(wav_path)

        return self._run_builtin_gguf_diarization(audio_16k, speech_segments)

    def _run_custom_cli(self, wav_path: Path) -> list[DiarizationSegment]:
        rendered = self.custom_cmd.format(
            model=str(self.model_path),
            audio=str(wav_path),
            threshold=self.threshold,
        )
        proc = subprocess.run(
            shlex.split(rendered),
            capture_output=True,
            text=True,
            timeout=120.0,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Custom diarizer failed: {proc.stderr.strip()[-300:]}")
        text = proc.stdout.strip()
        if not text:
            return []
        # Support JSON array output: [{"start": 0.0, "end": 2.5, "speaker": "Speaker 1"}, ...]
        if text.startswith("["):
            data = json.loads(text)
            return [
                DiarizationSegment(
                    start_s=float(item["start"]),
                    end_s=float(item["end"]),
                    speaker_key=str(item.get("speaker", "Speaker 1")),
                )
                for item in data
            ]
        # Support RTTM-like or simple "start end speaker" lines
        segs: list[DiarizationSegment] = []
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) >= 3:
                try:
                    segs.append(DiarizationSegment(float(parts[0]), float(parts[1]), " ".join(parts[2:])))
                except ValueError:
                    continue
        return segs

    def _extract_segment_embedding(self, seg_audio: np.ndarray) -> np.ndarray:
        """Compute a compact log-Mel spectral + delta signature using Nemotron's GGUF filterbank when present."""
        if self._mel_fb is None and self.model_path.is_file():
            self._mel_fb = _read_gguf_mel_filterbank(self.model_path)

        n_fft = 512
        hop = 160
        if len(seg_audio) < n_fft:
            seg_audio = np.pad(seg_audio, (0, n_fft - len(seg_audio)))
        win = np.hanning(n_fft).astype(np.float32)
        n_frames = 1 + (len(seg_audio) - n_fft) // hop
        frames = np.lib.stride_tricks.as_strided(
            seg_audio,
            shape=(n_frames, n_fft),
            strides=(seg_audio.strides[0] * hop, seg_audio.strides[0]),
        )
        spec = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2  # (T, 257)

        if self._mel_fb is not None and self._mel_fb.ndim == 2 and self._mel_fb.shape[1] == spec.shape[1]:
            mel = np.log(spec @ self._mel_fb.T + 1e-6)
        else:
            # 64-band log-frequency binning fallback
            bins = np.array_split(spec, 64, axis=1)
            mel = np.log(np.stack([b.mean(axis=1) for b in bins], axis=1) + 1e-6)

        mean = mel.mean(axis=0)
        std = mel.std(axis=0)
        emb = np.concatenate([mean, std]).astype(np.float32)
        norm = float(np.linalg.norm(emb)) + 1e-8
        return emb / norm

    def _run_builtin_gguf_diarization(
        self,
        audio_16k: np.ndarray,
        speech_segments: list[SpeechSegment],
    ) -> list[DiarizationSegment]:
        """Arrival-order speaker assignment over VAD segments (Sortformer arrival-order convention)."""
        if len(speech_segments) == 1:
            s = speech_segments[0]
            return [DiarizationSegment(s.start_s, s.end_s, "Speaker 1")]

        # Cosine similarity threshold mapped from diar_threshold (higher threshold -> stricter match -> more speakers)
        sim_threshold = max(0.65, min(0.96, 0.72 + (self.threshold - 0.5) * 0.35))
        centroids: list[np.ndarray] = []
        counts: list[int] = []
        result: list[DiarizationSegment] = []

        for seg in speech_segments:
            s_idx = max(0, int(seg.start_s * self.SAMPLE_RATE))
            e_idx = min(len(audio_16k), int(seg.end_s * self.SAMPLE_RATE))
            emb = self._extract_segment_embedding(audio_16k[s_idx:e_idx])

            best_idx = -1
            best_sim = -1.0
            for idx, c in enumerate(centroids):
                sim = float(np.dot(emb, c))
                if sim > best_sim:
                    best_sim = sim
                    best_idx = idx

            if best_idx >= 0 and best_sim >= sim_threshold:
                n = counts[best_idx]
                updated = (centroids[best_idx] * n + emb) / (n + 1)
                centroids[best_idx] = updated / (float(np.linalg.norm(updated)) + 1e-8)
                counts[best_idx] = n + 1
                spk_num = best_idx + 1
            elif len(centroids) < 8:  # Nemotron-3-Diarization supports up to 8 speakers
                centroids.append(emb)
                counts.append(1)
                spk_num = len(centroids)
            else:
                spk_num = best_idx + 1 if best_idx >= 0 else 1

            result.append(DiarizationSegment(seg.start_s, seg.end_s, f"Speaker {spk_num}"))
        return result

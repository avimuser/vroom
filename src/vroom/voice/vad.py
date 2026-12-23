from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
import soundfile as sf


@dataclass(frozen=True)
class SpeechSegment:
    start_s: float
    end_s: float

    @property
    def duration_s(self) -> float:
        return max(0.0, self.end_s - self.start_s)


def load_audio_16k_mono(audio_path: str | Path) -> np.ndarray:
    """Load audio as float32 16 kHz mono numpy array."""
    data, sr = sf.read(str(audio_path), dtype="float32", always_2d=False)
    if data.ndim == 2:
        data = np.mean(data, axis=1)
    if sr != 16000 and len(data) > 0:
        # Linear resample to 16 kHz
        target_len = int(round(len(data) * 16000.0 / sr))
        x_old = np.linspace(0.0, 1.0, num=len(data), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        data = np.interp(x_new, x_old, data).astype(np.float32)
    return np.ascontiguousarray(data, dtype=np.float32)


class SileroVAD:
    """Silero VAD v5 ONNX voice activity detector (16 kHz mono, CPU)."""

    SAMPLE_RATE = 16000
    WINDOW_SIZE = 512
    CONTEXT_SIZE = 64

    def __init__(
        self,
        model_path: str | Path,
        *,
        threshold: float = 0.5,
        min_speech_ms: int = 250,
        min_silence_ms: int = 300,
        speech_pad_ms: int = 80,
    ) -> None:
        self.model_path = Path(model_path).expanduser()
        self.threshold = float(threshold)
        self.min_speech_ms = int(min_speech_ms)
        self.min_silence_ms = int(min_silence_ms)
        self.speech_pad_ms = int(speech_pad_ms)
        self._session: ort.InferenceSession | None = None

    def _get_session(self) -> ort.InferenceSession | None:
        if self._session is not None:
            return self._session
        if not self.model_path.is_file():
            return None
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(self.model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        return self._session

    def detect_speech(self, audio: np.ndarray) -> list[SpeechSegment]:
        if len(audio) == 0:
            return []

        session = self._get_session()
        if session is None:
            return self._energy_fallback(audio)

        probs = self._run_silero_probs(session, audio)
        return self._probs_to_segments(probs, total_samples=len(audio))

    def _run_silero_probs(self, session: ort.InferenceSession, audio: np.ndarray) -> list[float]:
        input_names = {inp.name for inp in session.get_inputs()}
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, self.CONTEXT_SIZE), dtype=np.float32)
        sr = np.array(self.SAMPLE_RATE, dtype=np.int64)

        probs: list[float] = []
        for start in range(0, len(audio), self.WINDOW_SIZE):
            chunk = audio[start : start + self.WINDOW_SIZE]
            if len(chunk) < self.WINDOW_SIZE:
                chunk = np.pad(chunk, (0, self.WINDOW_SIZE - len(chunk)))
            x = chunk.reshape(1, -1)
            if "state" in input_names:
                x_ctx = np.concatenate([context, x], axis=1)
                out, state = session.run(None, {"input": x_ctx, "state": state, "sr": sr})
                context = x_ctx[:, -self.CONTEXT_SIZE :]
                probs.append(float(out.squeeze()))
            else:
                # Silero v4 fallback (h/c inputs)
                h = state[0:1]
                c = state[1:2]
                out, h, c = session.run(None, {"input": x, "h": h, "c": c, "sr": sr})
                state = np.concatenate([h, c], axis=0)
                probs.append(float(out.squeeze()))
        return probs

    def _probs_to_segments(self, probs: list[float], total_samples: int) -> list[SpeechSegment]:
        min_speech_samples = int(self.SAMPLE_RATE * self.min_speech_ms / 1000)
        min_silence_samples = int(self.SAMPLE_RATE * self.min_silence_ms / 1000)
        pad_samples = int(self.SAMPLE_RATE * self.speech_pad_ms / 1000)
        neg_threshold = max(self.threshold - 0.15, 0.01)

        triggered = False
        temp_end = 0
        current_start = 0
        raw_segments: list[tuple[int, int]] = []

        for i, prob in enumerate(probs):
            sample_pos = i * self.WINDOW_SIZE
            if prob >= self.threshold and temp_end:
                temp_end = 0
            if prob >= self.threshold and not triggered:
                triggered = True
                current_start = sample_pos
                continue
            if prob < neg_threshold and triggered:
                if not temp_end:
                    temp_end = sample_pos
                if sample_pos - temp_end >= min_silence_samples:
                    if temp_end - current_start >= min_speech_samples:
                        raw_segments.append((current_start, temp_end))
                    triggered = False
                    temp_end = 0

        if triggered:
            end_pos = total_samples
            if end_pos - current_start >= min_speech_samples:
                raw_segments.append((current_start, end_pos))

        segments: list[SpeechSegment] = []
        for s, e in raw_segments:
            ps = max(0, s - pad_samples)
            pe = min(total_samples, e + pad_samples)
            if segments and ps <= int(segments[-1].end_s * self.SAMPLE_RATE):
                prev = segments[-1]
                segments[-1] = SpeechSegment(prev.start_s, pe / self.SAMPLE_RATE)
            else:
                segments.append(SpeechSegment(ps / self.SAMPLE_RATE, pe / self.SAMPLE_RATE))
        return segments

    def _energy_fallback(self, audio: np.ndarray) -> list[SpeechSegment]:
        win = self.WINDOW_SIZE
        energies = [
            float(np.sqrt(np.mean(np.square(audio[i : i + win])) + 1e-12))
            for i in range(0, len(audio), win)
        ]
        peak = max(energies) if energies else 0.0
        if peak < 1e-4:
            return []
        probs = [min(1.0, e / (peak * 0.4 + 1e-6)) for e in energies]
        return self._probs_to_segments(probs, total_samples=len(audio))

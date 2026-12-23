from __future__ import annotations

import math
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

import numpy as np
import sounddevice as sd
import soundfile as sf


def list_input_devices() -> list[dict[str, str]]:
    """Return available audio input devices for Settings dropdown."""
    devices: list[dict[str, str]] = [{"id": "", "name": "System Default"}]
    try:
        for idx, dev in enumerate(sd.query_devices()):
            if int(dev.get("max_input_channels", 0)) > 0:
                name = str(dev.get("name", f"Device {idx}"))
                devices.append({"id": name, "name": name})
    except Exception:
        pass
    return devices


class VoiceRecorder:
    """Records 16 kHz mono PCM16 .wav audio co-located with a Markdown note."""

    SAMPLE_RATE = 16000
    CHANNELS = 1

    def __init__(
        self,
        *,
        on_level: Callable[[float], None] | None = None,
        on_elapsed: Callable[[float], None] | None = None,
    ) -> None:
        self._on_level = on_level
        self._on_elapsed = on_elapsed
        self._stream: sd.InputStream | None = None
        self._frames: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._recording = False
        self._paused = False
        self._target_path: Path | None = None
        self._total_samples = 0

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def target_path(self) -> Path | None:
        return self._target_path

    def _resolve_device(self, device_name: str) -> int | str | None:
        if not device_name or not device_name.strip():
            return None
        try:
            for idx, dev in enumerate(sd.query_devices()):
                if int(dev.get("max_input_channels", 0)) > 0 and dev.get("name") == device_name:
                    return idx
        except Exception:
            pass
        return None

    def start(self, note_abs_path: str | Path, device_name: str = "") -> Path:
        with self._lock:
            if self._recording:
                raise RuntimeError("Recording is already in progress")
            note_p = Path(note_abs_path).expanduser().resolve()
            note_p.parent.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            wav_name = f"{note_p.stem}_voice_{stamp}.wav"
            self._target_path = note_p.parent / wav_name
            self._frames = []
            self._total_samples = 0
            self._paused = False
            self._recording = True

        device = self._resolve_device(device_name)

        def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:  # noqa: ARG001
            if not self._recording:
                return
            if self._paused:
                if self._on_level:
                    self._on_level(0.0)
                return
            chunk = indata[:, 0].copy()
            with self._lock:
                self._frames.append(chunk)
                self._total_samples += len(chunk)
                elapsed = self._total_samples / float(self.SAMPLE_RATE)
            rms = float(np.sqrt(np.mean(np.square(chunk)) + 1e-12))
            level = max(0.0, min(1.0, math.sqrt(rms) * 2.2))
            if self._on_level:
                self._on_level(level)
            if self._on_elapsed:
                self._on_elapsed(elapsed)

        self._stream = sd.InputStream(
            samplerate=self.SAMPLE_RATE,
            channels=self.CHANNELS,
            dtype="float32",
            blocksize=1024,
            device=device,
            callback=_callback,
        )
        self._stream.start()
        return self._target_path

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def stop(self) -> Path | None:
        stream = self._stream
        self._stream = None
        self._recording = False
        self._paused = False
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        if self._on_level:
            self._on_level(0.0)

        with self._lock:
            target = self._target_path
            frames = list(self._frames)
            self._frames.clear()
            self._target_path = None

        if target is None or not frames:
            return None

        audio = np.concatenate(frames, axis=0)
        audio = np.clip(audio, -1.0, 1.0)
        sf.write(str(target), audio, self.SAMPLE_RATE, subtype="PCM_16")
        return target

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from vroom.config import AppConfig
from vroom.db.database import Database
from vroom.notes.syntax import rename_speaker_in_voice_block, update_voice_transcript
from vroom.notes.vault import Vault
from vroom.voice.asr import Qwen3ASRRunner
from vroom.voice.diarizer import SortformerDiarizer
from vroom.voice.vad import SileroVAD, load_audio_16k_mono


def _fmt_ts(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


@dataclass(frozen=True)
class TranscriptTurn:
    start_s: float
    end_s: float
    speaker_key: str
    display_name: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


class VoicePipeline:
    """End-to-end local voice pipeline: Silero VAD -> Nemotron Diarization -> Qwen3-ASR -> inline note block."""

    def __init__(self, config: AppConfig, db: Database, vault: Vault) -> None:
        self.config = config
        self.db = db
        self.vault = vault

    def get_speaker_labels(self, audio_rel_path: str) -> dict[str, str]:
        with self.db.read() as conn:
            rows = conn.execute(
                "SELECT speaker_key, display_name FROM speaker_labels WHERE audio_rel_path = ?",
                (audio_rel_path,),
            ).fetchall()
            return {r["speaker_key"]: r["display_name"] for r in rows}

    def set_speaker_label(
        self,
        audio_rel_path: str,
        speaker_key: str,
        display_name: str,
        note_rel_path: str | None = None,
    ) -> str | None:
        clean_name = display_name.strip()
        if not clean_name:
            raise ValueError("Speaker name cannot be empty")

        existing = self.get_speaker_labels(audio_rel_path)
        old_display = existing.get(speaker_key, speaker_key)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        with self.db.write() as conn:
            conn.execute(
                """
                INSERT INTO speaker_labels(audio_rel_path, speaker_key, display_name, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(audio_rel_path, speaker_key) DO UPDATE SET
                    display_name = excluded.display_name,
                    updated_at = excluded.updated_at
                """,
                (audio_rel_path, speaker_key, clean_name, now),
            )

        if note_rel_path:
            content = self.vault.read_note(note_rel_path)
            audio_filename = Path(audio_rel_path).name
            updated = rename_speaker_in_voice_block(content, audio_filename, old_display, clean_name)
            if updated == content and old_display != speaker_key:
                updated = rename_speaker_in_voice_block(content, audio_filename, speaker_key, clean_name)
            if updated != content:
                self.vault.write_note(note_rel_path, updated)
                return updated
        return None

    def transcribe_note_audio(
        self,
        note_rel_path: str,
        audio_filename: str,
        *,
        on_progress: Callable[[str], None] | None = None,
    ) -> tuple[list[TranscriptTurn], str]:
        note_abs = self.vault.resolve_path(note_rel_path)
        wav_abs = (note_abs.parent / audio_filename).resolve()
        if not wav_abs.is_file():
            raise FileNotFoundError(f"Audio file not found: {wav_abs}")

        audio_rel_path = wav_abs.relative_to(self.vault.root).as_posix()

        if on_progress:
            on_progress("Running Silero VAD speech detection…")
        audio_16k = load_audio_16k_mono(wav_abs)
        vad = SileroVAD(
            self.config.vad_model_path,
            threshold=self.config.vad_threshold,
            min_speech_ms=self.config.vad_min_speech_ms,
            min_silence_ms=self.config.vad_min_silence_ms,
        )
        speech_segments = vad.detect_speech(audio_16k)
        if not speech_segments:
            raise RuntimeError("No speech detected in recording (try lowering Silero VAD threshold).")

        if on_progress:
            on_progress(f"Diarizing {len(speech_segments)} speech segment(s)…")
        diarizer = SortformerDiarizer(
            model_path=self.config.diar_model_path,
            backend=self.config.diar_backend,
            custom_cmd=self.config.diar_custom_cmd,
            threshold=self.config.diar_threshold,
        )
        diar_segments = diarizer.diarize(audio_16k, speech_segments, wav_path=wav_abs)

        label_map = self.get_speaker_labels(audio_rel_path)
        asr = Qwen3ASRRunner(
            model_path=self.config.asr_model_path,
            mmproj_path=self.config.asr_mmproj_path,
            backend=self.config.asr_backend,
            custom_cmd=self.config.asr_custom_cmd,
            server_bin=self.config.llama_server_bin,
            gpu_layers=self.config.asr_gpu_layers,
            threads=self.config.asr_threads,
            language=self.config.asr_language,
            port=self.config.asr_port,
        )

        turns: list[TranscriptTurn] = []
        for idx, dseg in enumerate(diar_segments, start=1):
            if on_progress:
                on_progress(f"Transcribing segment {idx}/{len(diar_segments)}…")
            s_idx = max(0, int(dseg.start_s * 16000))
            e_idx = min(len(audio_16k), int(dseg.end_s * 16000))
            text = asr.transcribe_segment(audio_16k[s_idx:e_idx])
            if not text:
                continue
            display_name = label_map.get(dseg.speaker_key, dseg.speaker_key)
            turns.append(
                TranscriptTurn(
                    start_s=dseg.start_s,
                    end_s=dseg.end_s,
                    speaker_key=dseg.speaker_key,
                    display_name=display_name,
                    text=text,
                )
            )

        # Persist default speaker keys so user can rename them cleanly
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with self.db.write() as conn:
            for turn in turns:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO speaker_labels(audio_rel_path, speaker_key, display_name, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (audio_rel_path, turn.speaker_key, turn.display_name, now),
                )

        # Write inline transcript directly into the Markdown note
        transcript_lines = [
            (f"{_fmt_ts(t.start_s)} – {_fmt_ts(t.end_s)}", t.display_name, t.text)
            for t in turns
        ]
        note_content = self.vault.read_note(note_rel_path)
        updated_content = update_voice_transcript(note_content, audio_filename, transcript_lines)
        self.vault.write_note(note_rel_path, updated_content)
        return turns, updated_content

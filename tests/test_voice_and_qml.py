from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from vroom.config import AppConfig, default_models_dir
from vroom.db.database import Database
from vroom.notes.syntax import insert_voice_block, update_voice_transcript
from vroom.notes.vault import Vault
from vroom.theme import generate_material_palette
from vroom.voice.diarizer import SortformerDiarizer
from vroom.voice.pipeline import VoicePipeline
from vroom.voice.vad import SileroVAD, SpeechSegment


def test_material_you_palette_generation() -> None:
    dark = generate_material_palette("#6750A4", dark_mode=True)
    light = generate_material_palette("#6750A4", dark_mode=False)
    assert dark.dark_mode is True
    assert light.dark_mode is False
    assert dark.surface != light.surface
    assert dark.primary.startswith("#") and len(dark.primary) == 7


def test_silero_vad_and_nemotron_diarizer_models() -> None:
    mdir = default_models_dir()
    sr = 16000
    t = np.linspace(0, 1.5, int(sr * 1.5), dtype=np.float32)
    # Two distinct spectral segments separated by silence
    seg1 = 0.25 * np.sin(2 * np.pi * 220 * t[: int(sr * 0.5)])
    sil = np.zeros(int(sr * 0.5), dtype=np.float32)
    seg2 = 0.25 * np.sin(2 * np.pi * 660 * t[: int(sr * 0.5)])
    audio = np.concatenate([seg1, sil, seg2]).astype(np.float32)

    vad = SileroVAD(mdir / "silero_vad.onnx", threshold=0.3)
    # Should execute cleanly without error via onnxruntime
    _ = vad.detect_speech(audio)

    diar = SortformerDiarizer(model_path=str(mdir / "Nemotron-3-Diarization.q8_0.gguf"))
    diar_segs = diar.diarize(
        audio,
        [SpeechSegment(0.0, 0.5), SpeechSegment(1.0, 1.5)],
    )
    assert len(diar_segs) == 2
    assert diar_segs[0].speaker_key == "Speaker 1"


def test_voice_speaker_rename_updates_sqlite_and_note(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    db = Database(tmp_path / "vroom.db")
    cfg = AppConfig(vault_path=str(vault.root), db_path=str(db.db_path))
    pipeline = VoicePipeline(cfg, db, vault)

    note = vault.create_note("Standup", project="Team", content="# Standup\n")
    content = insert_voice_block(vault.read_note(note.rel_path), "standup_voice.wav")
    content = update_voice_transcript(
        content,
        "standup_voice.wav",
        [("00:00 – 00:04", "Speaker 1", "Good morning everyone.")],
    )
    vault.write_note(note.rel_path, content)

    updated = pipeline.set_speaker_label(
        "Team/standup_voice.wav",
        "Speaker 1",
        "Alice",
        note_rel_path=note.rel_path,
    )
    assert updated is not None
    assert "> **[00:00 – 00:04] Alice:** Good morning everyone." in updated
    assert pipeline.get_speaker_labels("Team/standup_voice.wav")["Speaker 1"] == "Alice"


def test_nuitka_build_script_dry_run() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    script = repo_root / "scripts" / "build_nuitka.py"
    proc = subprocess.run(
        [sys.executable, str(script), "--dry-run"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--onefile" in proc.stdout
    assert "--enable-plugin=pyside6" in proc.stdout


def test_qml_main_window_loads_cleanly_offscreen(tmp_path: Path) -> None:
    """Headless Qt Quick smoke test verifying Main.qml parses and binds with zero errors."""
    code = f"""
import os, sys
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_QUICK_CONTROLS_STYLE'] = 'Basic'
os.environ['VROOM_CONFIG_PATH'] = {str(tmp_path / 'settings.json')!r}

from pathlib import Path
from PySide6.QtCore import QUrl, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from vroom.bridge.controller import AppController
from vroom.bridge.theme_bridge import ThemeBridge
from vroom.config import AppConfig

warnings = []
def handler(mode, ctx, msg):
    if 'Main.qml' in msg or 'views/' in msg or 'components/' in msg or 'ReferenceError' in msg or 'TypeError' in msg:
        warnings.append(msg)
qInstallMessageHandler(handler)

app = QGuiApplication(sys.argv)
cfg = AppConfig(vault_path={str(tmp_path / 'vault')!r}, db_path={str(tmp_path / 'vroom.db')!r}, sync_port=0)
theme = ThemeBridge(cfg.seed_color, cfg.dark_mode)
ctrl = AppController(cfg, theme)
engine = QQmlApplicationEngine()
qml_root = Path('src/vroom/qml').resolve()
engine.addImportPath(str(qml_root))
engine.rootContext().setContextProperty('theme', theme)
engine.rootContext().setContextProperty('appController', ctrl)
engine.load(QUrl.fromLocalFile(str(qml_root / 'Main.qml')))
ok = bool(engine.rootObjects())
ctrl.shutdown()
if not ok or warnings:
    print('QML_ERRORS:', warnings)
    sys.exit(1)
print('QML_LOAD_OK')
"""
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        timeout=25.0,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "QML_LOAD_OK" in proc.stdout

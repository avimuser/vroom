from __future__ import annotations

from pathlib import Path

from vroom.notes.syntax import (
    format_todo_ref,
    insert_voice_block,
    parse_todo_refs,
    parse_voice_blocks,
    rename_speaker_in_voice_block,
    update_voice_transcript,
)
from vroom.notes.vault import Vault


def test_vault_projects_and_notes_crud(tmp_path: Path) -> None:
    vault = Vault(tmp_path / "vault")
    assert vault.list_projects() == []

    proj = vault.create_project("Work")
    assert proj == "Work"
    assert vault.list_projects() == ["Work"]

    root_note = vault.create_note("Inbox", project=None, content="# Inbox\nHello")
    proj_note = vault.create_note("Roadmap", project="Work", content="# Roadmap\nQ1")

    assert root_note.project is None
    assert proj_note.project == "Work"
    assert len(vault.list_notes()) == 2
    assert len(vault.list_notes(project="Work")) == 1
    assert len(vault.list_notes(root_only=True)) == 1

    moved = vault.move_note(root_note.rel_path, "Work")
    assert moved.project == "Work"
    assert len(vault.list_notes(project="Work")) == 2

    moved_back = vault.move_note(moved.rel_path, None)
    assert moved_back.project is None

    renamed = vault.rename_note(proj_note.rel_path, "Q1 Plan")
    assert renamed.title == "Q1 Plan"
    assert vault.read_note(renamed.rel_path) == "# Roadmap\nQ1"

    assert vault.delete_note(renamed.rel_path) is True
    assert len(vault.list_notes(project="Work")) == 0


def test_todo_and_voice_inline_syntax() -> None:
    ref = format_todo_ref("T-101", "Fix RAG indexing")
    assert ref == "@TODO[id:T-101](Fix RAG indexing)"

    md = f"# Meeting\nNeed to {ref} and @TODO[id:T-102](Ship Nuitka build).\n"
    parsed = parse_todo_refs(md)
    assert [(r.display_id, r.title) for r in parsed] == [
        ("T-101", "Fix RAG indexing"),
        ("T-102", "Ship Nuitka build"),
    ]

    md_with_voice = insert_voice_block(md, "meeting_voice_20261224.wav")
    blocks = parse_voice_blocks(md_with_voice)
    assert len(blocks) == 1
    assert blocks[0].filename == "meeting_voice_20261224.wav"

    md_transcribed = update_voice_transcript(
        md_with_voice,
        "meeting_voice_20261224.wav",
        [
            ("00:00 – 00:05", "Speaker 1", "Hello team."),
            ("00:05 – 00:09", "Speaker 2", "Let's ship vroom."),
        ],
    )
    assert "> **[00:00 – 00:05] Speaker 1:** Hello team." in md_transcribed

    md_renamed = rename_speaker_in_voice_block(
        md_transcribed,
        "meeting_voice_20261224.wav",
        "Speaker 1",
        "Alice",
    )
    assert "> **[00:00 – 00:05] Alice:** Hello team." in md_renamed
    assert "> **[00:05 – 00:09] Speaker 2:** Let's ship vroom." in md_renamed

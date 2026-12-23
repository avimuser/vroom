from __future__ import annotations

import re
from dataclasses import dataclass

TODO_REF_RE = re.compile(r"@TODO\[id:(T-\d+)\]\(([^)\n]*)\)")
VOICE_BLOCK_RE = re.compile(
    r'<!--\s*vroom:voice\s+file="([^"]+)"\s*-->\s*(.*?)\s*<!--\s*/vroom:voice\s*-->',
    re.DOTALL,
)
SPEAKER_LINE_RE = re.compile(
    r"^(>\s*\*\*\[[^\]]+\]\s*)([^:*]+)(:\*\*.*)$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class TodoRef:
    display_id: str
    title: str
    start: int
    end: int


@dataclass(frozen=True)
class VoiceBlock:
    filename: str
    body: str
    start: int
    end: int


def format_todo_ref(display_id: str, title: str) -> str:
    safe_title = title.replace(")", " ").replace("\n", " ").strip()
    return f"@TODO[id:{display_id}]({safe_title})"


def parse_todo_refs(text: str) -> list[TodoRef]:
    refs: list[TodoRef] = []
    for match in TODO_REF_RE.finditer(text):
        refs.append(
            TodoRef(
                display_id=match.group(1),
                title=match.group(2),
                start=match.start(),
                end=match.end(),
            )
        )
    return refs


def parse_voice_blocks(text: str) -> list[VoiceBlock]:
    blocks: list[VoiceBlock] = []
    for match in VOICE_BLOCK_RE.finditer(text):
        blocks.append(
            VoiceBlock(
                filename=match.group(1),
                body=match.group(2),
                start=match.start(),
                end=match.end(),
            )
        )
    return blocks


def format_voice_block(filename: str, transcript_lines: list[tuple[str, str, str]] | None = None) -> str:
    """Format a delimited plain-text voice recording + optional speaker-labeled transcript block.

    transcript_lines: list of (timestamp_range, speaker_name, utterance_text)
    """
    lines = [
        f'<!-- vroom:voice file="{filename}" -->',
        f"🎙️ [{filename}]({filename})",
    ]
    if transcript_lines:
        lines.append("")
        for ts_range, speaker, utterance in transcript_lines:
            clean_text = " ".join(utterance.strip().splitlines())
            lines.append(f"> **[{ts_range}] {speaker}:** {clean_text}")
    lines.append("<!-- /vroom:voice -->")
    return "\n".join(lines)


def insert_voice_block(text: str, filename: str) -> str:
    block = format_voice_block(filename)
    if not text:
        return block + "\n"
    sep = "\n\n" if not text.endswith("\n\n") else ""
    if text.endswith("\n") and not text.endswith("\n\n"):
        sep = "\n"
    return f"{text}{sep}{block}\n"


def update_voice_transcript(
    text: str,
    filename: str,
    transcript_lines: list[tuple[str, str, str]],
) -> str:
    new_block = format_voice_block(filename, transcript_lines)
    for block in parse_voice_blocks(text):
        if block.filename == filename:
            return text[: block.start] + new_block + text[block.end :]
    return insert_voice_block(text, filename).replace(format_voice_block(filename), new_block, 1)


def rename_speaker_in_voice_block(
    text: str,
    filename: str,
    old_name: str,
    new_name: str,
) -> str:
    for block in parse_voice_blocks(text):
        if block.filename != filename:
            continue

        def _replace(match: re.Match[str]) -> str:
            speaker = match.group(2).strip()
            if speaker == old_name.strip():
                return f"{match.group(1)}{new_name.strip()}{match.group(3)}"
            return match.group(0)

        full_block = text[block.start : block.end]
        updated = SPEAKER_LINE_RE.sub(_replace, full_block)
        return text[: block.start] + updated + text[block.end :]
    return text

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import httpx

from vroom.llm.server_manager import LlamaServerManager
from vroom.rag.retriever import HybridRetriever, RetrievedChunk


@dataclass(frozen=True)
class Citation:
    index: int
    rel_path: str
    title: str
    project: str | None
    heading: str
    start_line: int
    snippet: str

    def to_dict(self) -> dict:
        return asdict(self)


class ChatService:
    """Streams local LLM responses grounded in scoped RAG context with clickable citations."""

    def __init__(
        self,
        server_manager: LlamaServerManager,
        retriever: HybridRetriever,
        *,
        temperature: float = 0.2,
    ) -> None:
        self.server_manager = server_manager
        self.retriever = retriever
        self.temperature = temperature

    def build_context(
        self,
        query: str,
        *,
        scope: str = "all",
        project: str | None = None,
        rel_path: str | None = None,
        top_k: int = 6,
    ) -> tuple[str, list[Citation]]:
        chunks: list[RetrievedChunk] = self.retriever.retrieve(
            query,
            scope=scope,
            project=project,
            rel_path=rel_path,
            top_k=top_k,
        )
        citations: list[Citation] = []
        blocks: list[str] = []
        for idx, ch in enumerate(chunks, start=1):
            title = Path(ch.rel_path).stem
            snippet = " ".join(ch.content.split())[:140]
            citations.append(
                Citation(
                    index=idx,
                    rel_path=ch.rel_path,
                    title=title,
                    project=ch.project,
                    heading=ch.heading,
                    start_line=ch.start_line,
                    snippet=snippet,
                )
            )
            loc = f"{ch.rel_path}" + (f" > {ch.heading}" if ch.heading else "")
            blocks.append(f"[{idx}] ({loc}, line {ch.start_line}):\n{ch.content}")

        if not blocks:
            return "No matching notes were found for the selected scope.", []
        return "\n\n---\n\n".join(blocks), citations

    def stream_chat(
        self,
        *,
        query: str,
        history: list[dict[str, str]],
        scope: str = "all",
        project: str | None = None,
        rel_path: str | None = None,
        on_delta: Callable[[str], None],
        cancel_check: Callable[[], bool] | None = None,
    ) -> tuple[str, list[Citation]]:
        ok, status_msg = self.server_manager.ensure_running()
        if not ok:
            raise RuntimeError(status_msg)

        context_text, citations = self.build_context(
            query,
            scope=scope,
            project=project,
            rel_path=rel_path,
        )

        system_prompt = (
            "You are vroom, a concise and helpful local-first AI assistant for the user's personal notes. "
            "Answer using the provided note excerpts whenever relevant, and cite sources inline using [1], [2], etc. "
            "If the notes do not contain the answer, say so clearly.\n\n"
            f"### Retrieved Note Excerpts (Scope: {scope})\n{context_text}"
        )

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in history[-8:]:
            role = turn.get("role")
            content = turn.get("content", "")
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content})
        messages.append({"role": "user", "content": query})

        url = f"{self.server_manager.base_url}/v1/chat/completions"
        payload = {
            "messages": messages,
            "temperature": self.temperature,
            "stream": True,
        }

        full_text: list[str] = []
        with httpx.Client(timeout=None) as client:
            with client.stream("POST", url, json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if cancel_check and cancel_check():
                        break
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {}).get("content")
                    if delta:
                        full_text.append(delta)
                        on_delta(delta)

        return "".join(full_text), citations

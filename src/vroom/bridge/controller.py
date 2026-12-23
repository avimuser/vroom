from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from vroom.bridge.theme_bridge import ThemeBridge
from vroom.config import AppConfig
from vroom.db.database import Database
from vroom.llm.chat_service import ChatService
from vroom.llm.server_manager import LlamaServerManager
from vroom.notes.syntax import (
    format_todo_ref,
    insert_voice_block,
    parse_todo_refs,
    parse_voice_blocks,
)
from vroom.notes.vault import Vault
from vroom.notes.watcher import VaultWatcher
from vroom.rag.embedder import LlamaServerEmbedder
from vroom.rag.indexer import IncrementalIndexer
from vroom.rag.retriever import HybridRetriever
from vroom.search.ripgrep import ripgrep_search
from vroom.todos.service import TodoService
from vroom.todos.sync_client import sync_with_peer
from vroom.todos.sync_server import TodoSyncServer
from vroom.voice.pipeline import VoicePipeline
from vroom.voice.recorder import VoiceRecorder, list_input_devices


class AppController(QObject):
    """Main Qt/QML bridge coordinating vault, todos, sync, ripgrep, RAG/LLM, voice, and settings."""

    # Notes & Vault signals
    projectsChanged = Signal()
    notesChanged = Signal()
    currentNoteChanged = Signal()
    jumpToLineRequested = Signal(int)
    saveStatusChanged = Signal()

    # Todos & Sync signals
    todosChanged = Signal()
    syncStatusChanged = Signal()

    # Search signals
    searchResultsChanged = Signal()

    # RAG & Chat signals
    ragStatusChanged = Signal()
    chatMessagesChanged = Signal()
    chatStateChanged = Signal()

    # Voice signals
    voiceStateChanged = Signal()
    audioLevelChanged = Signal()
    recordingElapsedChanged = Signal()

    # Settings & Toast signals
    settingsChanged = Signal()
    toastRequested = Signal(str, bool)  # (message, is_error)

    # Internal thread-marshaling signals
    _vaultExternalChanged = Signal(list, list)
    _searchDone = Signal(int, list)
    _ragIndexed = Signal(str)
    _chatDelta = Signal(str)
    _chatFinished = Signal(list, str)
    _syncDone = Signal(bool, str)
    _voiceLevelSignal = Signal(float)
    _voiceElapsedSignal = Signal(float)
    _voiceProgressSignal = Signal(str)
    _voiceTranscribeDone = Signal(bool, str, str)

    def __init__(self, config: AppConfig, theme: ThemeBridge, parent=None) -> None:
        super().__init__(parent)
        self.config = config
        self.theme = theme

        # Core services
        self.vault = Vault(config.vault_path)
        self.vault.ensure_welcome_note()
        self.db = Database(config.db_path)
        self.todo_service = TodoService(self.db)

        self.embedder = LlamaServerEmbedder(
            server_bin=config.llama_server_bin,
            model_path=config.embed_model_path,
            port=config.embed_port,
            gpu_layers=config.embed_gpu_layers,
            threads=config.embed_threads,
        )
        self.indexer = IncrementalIndexer(self.db, self.vault, self.embedder)
        self.retriever = HybridRetriever(self.db, self.embedder)
        self.llm_manager = LlamaServerManager(
            server_bin=config.llama_server_bin,
            model_path=config.llm_model_path,
            port=config.llm_port,
            gpu_layers=config.llm_gpu_layers,
            ctx_size=config.llm_ctx_size,
            threads=config.llm_threads,
        )
        self.chat_service = ChatService(
            self.llm_manager,
            self.retriever,
            temperature=config.llm_temperature,
        )
        self.voice_pipeline = VoicePipeline(self.config, self.db, self.vault)

        # State fields
        self._selected_project: str = ""  # "" = all, "__root__" = no project, else folder name
        self._projects: list[str] = []
        self._notes: list[dict] = []
        self._current_note_path: str = ""
        self._current_note_title: str = ""
        self._current_note_project: str = ""
        self._current_note_content: str = ""
        self._current_note_audio_items: list[dict] = []
        self._current_note_todo_refs: list[dict] = []
        self._save_status: str = "Saved"

        self._todo_filter_query: str = ""
        self._todo_filter_project: str = ""  # "" = all, "__none__" = no project, else project
        self._todo_filter_status: str = "all"  # all | open | done
        self._todos: list[dict] = []
        self._sync_status: str = "Idle"
        self._sync_server_status: str = "Stopped"
        self._sync_busy: bool = False

        self._search_seq: int = 0
        self._search_results: list[dict] = []

        self._rag_status: str = "Indexing…"
        self._chat_scope: str = "all"
        self._chat_messages: list[dict] = []
        self._chat_streaming: bool = False
        self._chat_cancel: bool = False
        self._chat_status: str = "Ready"

        self._audio_level: float = 0.0
        self._recording_elapsed: float = 0.0
        self._voice_status: str = ""
        self._transcribing_file: str = ""
        self._input_devices: list[dict] = list_input_devices()

        self.recorder = VoiceRecorder(
            on_level=lambda lvl: self._voiceLevelSignal.emit(lvl),
            on_elapsed=lambda sec: self._voiceElapsedSignal.emit(sec),
        )

        # Wire internal marshaling signals to main-thread slots
        self._vaultExternalChanged.connect(self._handle_vault_external_changed)
        self._searchDone.connect(self._handle_search_done)
        self._ragIndexed.connect(self._handle_rag_indexed)
        self._chatDelta.connect(self._handle_chat_delta)
        self._chatFinished.connect(self._handle_chat_finished)
        self._syncDone.connect(self._handle_sync_done)
        self._voiceLevelSignal.connect(self._handle_voice_level)
        self._voiceElapsedSignal.connect(self._handle_voice_elapsed)
        self._voiceProgressSignal.connect(self._handle_voice_progress)
        self._voiceTranscribeDone.connect(self._handle_voice_transcribe_done)

        # Start P2P Todo Sync Server
        self.sync_server = TodoSyncServer(
            self.db,
            self.todo_service,
            port=config.sync_port,
            shared_token=config.sync_token,
            on_todos_merged=lambda _n: self._syncDone.emit(True, "Received sync update from peer"),
        )
        if config.sync_enabled and config.sync_port > 0:
            _ok, msg = self.sync_server.start()
            self._sync_server_status = msg
        else:
            self._sync_server_status = "Disabled"

        # Start File Watcher
        self.watcher = VaultWatcher(
            config.vault_path,
            on_changed=lambda mod, dele: self._vaultExternalChanged.emit(list(mod), list(dele)),
        )
        self.watcher.start()

        # Initial load
        self.refreshVault()
        self.refreshTodos()
        if self._notes:
            self.openNote(self._notes[0]["rel_path"], 0)
        self._trigger_background_vault_index()

    # ---------------- Lifecycle ----------------
    def shutdown(self) -> None:
        try:
            if self.recorder.is_recording:
                self.recorder.stop()
        except Exception:
            pass
        self.watcher.stop()
        self.sync_server.stop()
        self.llm_manager.stop()
        self.embedder.stop()

    # ---------------- Notes & Projects ----------------
    @Property("QVariantList", notify=projectsChanged)
    def projects(self) -> list[str]:
        return self._projects

    @Property(str, notify=projectsChanged)
    def selectedProject(self) -> str:
        return self._selected_project

    @Property("QVariantList", notify=notesChanged)
    def notes(self) -> list[dict]:
        return self._notes

    @Property(str, notify=currentNoteChanged)
    def currentNotePath(self) -> str:
        return self._current_note_path

    @Property(str, notify=currentNoteChanged)
    def currentNoteTitle(self) -> str:
        return self._current_note_title

    @Property(str, notify=currentNoteChanged)
    def currentNoteProject(self) -> str:
        return self._current_note_project

    @Property(str, notify=currentNoteChanged)
    def currentNoteContent(self) -> str:
        return self._current_note_content

    @Property("QVariantList", notify=currentNoteChanged)
    def currentNoteAudioItems(self) -> list[dict]:
        return self._current_note_audio_items

    @Property("QVariantList", notify=currentNoteChanged)
    def currentNoteTodoRefs(self) -> list[dict]:
        return self._current_note_todo_refs

    @Property(str, notify=saveStatusChanged)
    def saveStatus(self) -> str:
        return self._save_status

    @Slot()
    def refreshVault(self) -> None:
        self._projects = self.vault.list_projects()
        if self._selected_project == "__root__":
            items = self.vault.list_notes(root_only=True)
        elif self._selected_project:
            items = self.vault.list_notes(project=self._selected_project)
        else:
            items = self.vault.list_notes()
        self._notes = [
            {
                "rel_path": n.rel_path,
                "title": n.title,
                "project": n.project or "",
                "mtime": n.mtime,
            }
            for n in items
        ]
        self.projectsChanged.emit()
        self.notesChanged.emit()

    @Slot(str)
    def selectProject(self, project: str) -> None:
        self._selected_project = project
        self.refreshVault()

    @Slot(str)
    def createProject(self, name: str) -> None:
        if not name.strip():
            return
        safe = self.vault.create_project(name)
        self._selected_project = safe
        self.refreshVault()
        self.toastRequested.emit(f"Created project '{safe}'", False)

    @Slot(str, str)
    def createNote(self, title: str, project: str = "") -> None:
        proj = None
        if project and project not in ("__root__", "No Project"):
            proj = project
        elif not project and self._selected_project not in ("", "__root__"):
            proj = self._selected_project
        info = self.vault.create_note(title or "Untitled", project=proj)
        self.refreshVault()
        self.openNote(info.rel_path, 0)
        self._trigger_background_file_index(info.rel_path)

    @Slot(str, int)
    def openNote(self, rel_path: str, target_line: int = 0) -> None:
        if not rel_path:
            return
        try:
            content = self.vault.read_note(rel_path)
        except Exception as exc:
            self.toastRequested.emit(f"Could not open note: {exc}", True)
            return
        self._current_note_path = rel_path
        self._current_note_title = Path(rel_path).stem
        self._current_note_project = Vault.project_for_rel_path(rel_path) or ""
        self._current_note_content = content
        self._refresh_note_metadata(content)
        self._save_status = "Saved"
        self.saveStatusChanged.emit()
        self.currentNoteChanged.emit()
        if target_line > 0:
            self.jumpToLineRequested.emit(target_line)

    def _refresh_note_metadata(self, content: str) -> None:
        # Parse inline @TODO references and enrich with SQLite completion status
        refs = parse_todo_refs(content)
        enriched_refs: list[dict] = []
        seen_ids: set[str] = set()
        for ref in refs:
            if ref.display_id in seen_ids:
                continue
            seen_ids.add(ref.display_id)
            item = self.todo_service.get_by_display_id(ref.display_id)
            enriched_refs.append(
                {
                    "display_id": ref.display_id,
                    "title": item.title if item else ref.title,
                    "completed": item.completed if item else False,
                    "uuid": item.uuid if item else "",
                    "project": (item.project or "") if item else "",
                }
            )
        self._current_note_todo_refs = enriched_refs

        # Parse inline voice blocks + speaker labels
        blocks = parse_voice_blocks(content)
        audio_items: list[dict] = []
        note_dir = Path(self._current_note_path).parent if self._current_note_path else Path(".")
        for blk in blocks:
            audio_rel = (note_dir / blk.filename).as_posix()
            speakers = self.voice_pipeline.get_speaker_labels(audio_rel)
            has_transcript = "> **[" in blk.body
            audio_items.append(
                {
                    "filename": blk.filename,
                    "audio_rel_path": audio_rel,
                    "has_transcript": has_transcript,
                    "speakers": [
                        {"key": k, "name": v} for k, v in sorted(speakers.items())
                    ],
                }
            )
        self._current_note_audio_items = audio_items

    @Slot(str)
    def saveCurrentNote(self, content: str) -> None:
        if not self._current_note_path:
            return
        if content == self._current_note_content:
            return
        self._current_note_content = content
        try:
            self.vault.write_note(self._current_note_path, content)
            self._refresh_note_metadata(content)
            self._save_status = "Saved"
            self.saveStatusChanged.emit()
            self.currentNoteChanged.emit()
            self._trigger_background_file_index(self._current_note_path)
        except Exception as exc:
            self._save_status = "Save error"
            self.saveStatusChanged.emit()
            self.toastRequested.emit(f"Save failed: {exc}", True)

    @Slot(str)
    def renameCurrentNote(self, new_title: str) -> None:
        if not self._current_note_path or not new_title.strip():
            return
        old_path = self._current_note_path
        info = self.vault.rename_note(old_path, new_title)
        self._current_note_path = info.rel_path
        self._current_note_title = info.title
        self.refreshVault()
        self.currentNoteChanged.emit()
        self._trigger_background_file_remove(old_path)
        self._trigger_background_file_index(info.rel_path)

    @Slot(str)
    def moveCurrentNote(self, target_project: str) -> None:
        if not self._current_note_path:
            return
        old_path = self._current_note_path
        proj = None if target_project in ("", "__root__", "No Project") else target_project
        info = self.vault.move_note(old_path, proj)
        self._current_note_path = info.rel_path
        self._current_note_project = info.project or ""
        self.refreshVault()
        self.currentNoteChanged.emit()
        self._trigger_background_file_remove(old_path)
        self._trigger_background_file_index(info.rel_path)
        self.toastRequested.emit(f"Moved note to {info.project or 'Vault Root'}", False)

    @Slot(str)
    def deleteNote(self, rel_path: str) -> None:
        if not rel_path:
            return
        self.vault.delete_note(rel_path)
        self._trigger_background_file_remove(rel_path)
        self.refreshVault()
        if rel_path == self._current_note_path:
            if self._notes:
                self.openNote(self._notes[0]["rel_path"], 0)
            else:
                self._current_note_path = ""
                self._current_note_title = ""
                self._current_note_project = ""
                self._current_note_content = ""
                self._current_note_audio_items = []
                self._current_note_todo_refs = []
                self.currentNoteChanged.emit()

    @Slot(list, list)
    def _handle_vault_external_changed(self, modified: list, deleted: list) -> None:
        self.refreshVault()
        for rel in modified:
            self._trigger_background_file_index(rel)
            if rel == self._current_note_path:
                disk_text = self.vault.read_note(rel)
                if disk_text != self._current_note_content:
                    self._current_note_content = disk_text
                    self._refresh_note_metadata(disk_text)
                    self.currentNoteChanged.emit()
        for rel in deleted:
            self._trigger_background_file_remove(rel)

    # ---------------- Todos & P2P Sync ----------------
    @Property("QVariantList", notify=todosChanged)
    def todos(self) -> list[dict]:
        return self._todos

    @Property(str, notify=syncStatusChanged)
    def syncStatus(self) -> str:
        return self._sync_status

    @Property(str, notify=syncStatusChanged)
    def syncServerStatus(self) -> str:
        return self._sync_server_status

    @Property(bool, notify=syncStatusChanged)
    def syncBusy(self) -> bool:
        return self._sync_busy

    @Slot(str, str, str)
    def setTodoFilters(self, query: str, project: str, status: str) -> None:
        self._todo_filter_query = query
        self._todo_filter_project = project
        self._todo_filter_status = status
        self.refreshTodos()

    @Slot()
    def refreshTodos(self) -> None:
        completed_filter = None
        if self._todo_filter_status == "open":
            completed_filter = False
        elif self._todo_filter_status == "done":
            completed_filter = True

        no_proj = self._todo_filter_project == "__none__"
        proj = None if self._todo_filter_project in ("", "__none__") else self._todo_filter_project

        items = self.todo_service.list_todos(
            query=self._todo_filter_query,
            project=proj,
            no_project_only=no_proj,
            completed=completed_filter,
        )
        self._todos = [
            {
                "uuid": t.uuid,
                "display_id": t.display_id,
                "title": t.title,
                "completed": t.completed,
                "project": t.project or "",
                "source_note": t.source_note or "",
                "updated_at": t.updated_at,
            }
            for t in items
        ]
        self.todosChanged.emit()
        if self._current_note_path:
            self._refresh_note_metadata(self._current_note_content)
            self.currentNoteChanged.emit()

    @Slot(str, result="QVariantList")
    def todoAutocompleteSuggestions(self, query: str) -> list[dict]:
        items = self.todo_service.list_todos(query=query, limit=12)
        return [
            {
                "uuid": t.uuid,
                "display_id": t.display_id,
                "title": t.title,
                "completed": t.completed,
                "project": t.project or "",
                "ref_text": format_todo_ref(t.display_id, t.title),
            }
            for t in items
        ]

    @Slot(str, str, result="QVariantMap")
    def createTodo(self, title: str, project: str = "") -> dict:
        clean = title.strip()
        if not clean:
            return {}
        proj = None if project in ("", "__none__", "No Project") else project
        item = self.todo_service.create(
            clean,
            project=proj,
            source_note=self._current_note_path or None,
        )
        self.refreshTodos()
        return {
            "uuid": item.uuid,
            "display_id": item.display_id,
            "title": item.title,
            "completed": item.completed,
            "project": item.project or "",
            "ref_text": format_todo_ref(item.display_id, item.title),
        }

    @Slot(str, result="QVariantMap")
    def createInlineTodoForCurrentNote(self, title: str) -> dict:
        proj = self._current_note_project or ""
        return self.createTodo(title, proj)

    @Slot(str)
    def toggleTodo(self, todo_uuid: str) -> None:
        self.todo_service.toggle_completed(todo_uuid)
        self.refreshTodos()

    @Slot(str)
    def toggleTodoByDisplayId(self, display_id: str) -> None:
        self.todo_service.toggle_by_display_id(display_id)
        self.refreshTodos()

    @Slot(str, str, str)
    def updateTodo(self, todo_uuid: str, title: str, project: str) -> None:
        proj = None if project in ("", "__none__", "No Project") else project
        try:
            self.todo_service.update(todo_uuid, title=title, project=proj)
            self.refreshTodos()
        except ValueError as exc:
            self.toastRequested.emit(str(exc), True)

    @Slot(str)
    def deleteTodo(self, todo_uuid: str) -> None:
        self.todo_service.delete(todo_uuid)
        self.refreshTodos()

    @Slot()
    def syncNow(self) -> None:
        if self._sync_busy:
            return
        self._sync_busy = True
        self._sync_status = "Syncing with peer…"
        self.syncStatusChanged.emit()

        peer_url = self.config.sync_peer_url
        token = self.config.sync_token

        def _worker() -> None:
            res = sync_with_peer(self.db, self.todo_service, peer_url, token)
            self._syncDone.emit(res.ok, res.message)

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(bool, str)
    def _handle_sync_done(self, ok: bool, message: str) -> None:
        self._sync_busy = False
        self._sync_status = message
        self.syncStatusChanged.emit()
        self.refreshTodos()
        self.toastRequested.emit(message, not ok)

    # ---------------- Ripgrep Global Search ----------------
    @Property("QVariantList", notify=searchResultsChanged)
    def searchResults(self) -> list[dict]:
        return self._search_results

    @Slot(str)
    def runGlobalSearch(self, query: str) -> None:
        self._search_seq += 1
        seq = self._search_seq
        if not query.strip():
            self._search_results = []
            self.searchResultsChanged.emit()
            return

        vault_root = self.vault.root

        def _worker() -> None:
            matches = ripgrep_search(vault_root, query)
            self._searchDone.emit(seq, [m.to_dict() for m in matches])

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(int, list)
    def _handle_search_done(self, seq: int, results: list) -> None:
        if seq != self._search_seq:
            return
        self._search_results = results
        self.searchResultsChanged.emit()

    # ---------------- Incremental RAG & AI Chat ----------------
    @Property(str, notify=ragStatusChanged)
    def ragStatus(self) -> str:
        return self._rag_status

    @Property("QVariantList", notify=chatMessagesChanged)
    def chatMessages(self) -> list[dict]:
        return self._chat_messages

    @Property(str, notify=chatStateChanged)
    def chatScope(self) -> str:
        return self._chat_scope

    @Property(bool, notify=chatStateChanged)
    def chatStreaming(self) -> bool:
        return self._chat_streaming

    @Property(str, notify=chatStateChanged)
    def chatStatus(self) -> str:
        return self._chat_status

    @Slot(str)
    def setChatScope(self, scope: str) -> None:
        if scope in ("all", "project", "note"):
            self._chat_scope = scope
            self.chatStateChanged.emit()

    @Slot()
    def clearChat(self) -> None:
        self._chat_messages = []
        self.chatMessagesChanged.emit()

    @Slot()
    def stopChatStream(self) -> None:
        self._chat_cancel = True

    @Slot(str)
    def sendChatMessage(self, prompt: str) -> None:
        q = prompt.strip()
        if not q or self._chat_streaming:
            return

        history = [
            {"role": m["role"], "content": m["content"]}
            for m in self._chat_messages
            if m.get("role") in ("user", "assistant")
        ]
        self._chat_messages.append({"role": "user", "content": q, "citations": []})
        self._chat_messages.append({"role": "assistant", "content": "", "citations": []})
        self._chat_streaming = True
        self._chat_cancel = False
        self._chat_status = "Retrieving context & loading model…"
        self.chatMessagesChanged.emit()
        self.chatStateChanged.emit()

        scope = self._chat_scope
        proj = self._current_note_project or None
        rel = self._current_note_path or None

        def _worker() -> None:
            try:
                _full, citations = self.chat_service.stream_chat(
                    query=q,
                    history=history,
                    scope=scope,
                    project=proj,
                    rel_path=rel,
                    on_delta=lambda d: self._chatDelta.emit(d),
                    cancel_check=lambda: self._chat_cancel,
                )
                self._chatFinished.emit([c.to_dict() for c in citations], "")
            except Exception as exc:
                self._chatFinished.emit([], str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(str)
    def _handle_chat_delta(self, delta: str) -> None:
        if self._chat_messages and self._chat_messages[-1]["role"] == "assistant":
            self._chat_messages[-1]["content"] += delta
            if self._chat_status != "Streaming…":
                self._chat_status = "Streaming…"
                self.chatStateChanged.emit()
            self.chatMessagesChanged.emit()

    @Slot(list, str)
    def _handle_chat_finished(self, citations: list, error: str) -> None:
        self._chat_streaming = False
        if error:
            self._chat_status = f"Error: {error}"
            if self._chat_messages and self._chat_messages[-1]["role"] == "assistant":
                if not self._chat_messages[-1]["content"]:
                    self._chat_messages[-1]["content"] = f"⚠️ {error}"
            self.toastRequested.emit(error, True)
        else:
            self._chat_status = "Ready"
            if self._chat_messages and self._chat_messages[-1]["role"] == "assistant":
                self._chat_messages[-1]["citations"] = citations
        self.chatMessagesChanged.emit()
        self.chatStateChanged.emit()

    def _trigger_background_vault_index(self) -> None:
        self._rag_status = "Indexing vault…"
        self.ragStatusChanged.emit()

        def _worker() -> None:
            try:
                stats = self.indexer.index_vault()
                mode = "vec+FTS5" if self.embedder.is_configured else "FTS5"
                self._ragIndexed.emit(f"RAG ready ({stats['notes']} notes, {mode})")
            except Exception as exc:
                self._ragIndexed.emit(f"RAG error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _trigger_background_file_index(self, rel_path: str) -> None:
        def _worker() -> None:
            try:
                self.indexer.index_file(rel_path)
                mode = "vec+FTS5" if self.embedder.is_configured else "FTS5"
                self._ragIndexed.emit(f"RAG synced ({mode})")
            except Exception as exc:
                self._ragIndexed.emit(f"RAG error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _trigger_background_file_remove(self, rel_path: str) -> None:
        threading.Thread(target=self.indexer.remove_file, args=(rel_path,), daemon=True).start()

    @Slot(str)
    def _handle_rag_indexed(self, status: str) -> None:
        self._rag_status = status
        self.ragStatusChanged.emit()

    # ---------------- Voice Recording & Transcription ----------------
    @Property(bool, notify=voiceStateChanged)
    def isRecording(self) -> bool:
        return self.recorder.is_recording

    @Property(bool, notify=voiceStateChanged)
    def isPaused(self) -> bool:
        return self.recorder.is_paused

    @Property(float, notify=audioLevelChanged)
    def audioLevel(self) -> float:
        return self._audio_level

    @Property(float, notify=recordingElapsedChanged)
    def recordingElapsed(self) -> float:
        return self._recording_elapsed

    @Property(str, notify=voiceStateChanged)
    def voiceStatus(self) -> str:
        return self._voice_status

    @Property(str, notify=voiceStateChanged)
    def transcribingFile(self) -> str:
        return self._transcribing_file

    @Property("QVariantList", notify=settingsChanged)
    def inputDevices(self) -> list[dict]:
        return self._input_devices

    @Slot()
    def startRecording(self) -> None:
        if not self._current_note_path:
            self.toastRequested.emit("Open or create a note before recording", True)
            return
        try:
            note_abs = self.vault.resolve_path(self._current_note_path)
            self.recorder.start(note_abs, device_name=self.config.mic_device)
            self._recording_elapsed = 0.0
            self._voice_status = "Recording…"
            self.recordingElapsedChanged.emit()
            self.voiceStateChanged.emit()
        except Exception as exc:
            self.toastRequested.emit(f"Microphone error: {exc}", True)

    @Slot()
    def togglePauseRecording(self) -> None:
        if not self.recorder.is_recording:
            return
        if self.recorder.is_paused:
            self.recorder.resume()
            self._voice_status = "Recording…"
        else:
            self.recorder.pause()
            self._voice_status = "Paused"
        self.voiceStateChanged.emit()

    @Slot()
    def stopRecording(self) -> None:
        if not self.recorder.is_recording:
            return
        wav_path = self.recorder.stop()
        self._voice_status = ""
        self.voiceStateChanged.emit()
        if wav_path is None:
            self.toastRequested.emit("No audio captured", True)
            return
        updated = insert_voice_block(self._current_note_content, wav_path.name)
        self.saveCurrentNote(updated)
        self.toastRequested.emit(f"Saved voice note: {wav_path.name}", False)

    @Slot(str)
    def transcribeAudio(self, audio_filename: str) -> None:
        if not self._current_note_path or not audio_filename:
            return
        if self._transcribing_file:
            return
        self._transcribing_file = audio_filename
        self._voice_status = "Starting transcription…"
        self.voiceStateChanged.emit()

        note_rel = self._current_note_path

        def _worker() -> None:
            try:
                turns, updated_content = self.voice_pipeline.transcribe_note_audio(
                    note_rel,
                    audio_filename,
                    on_progress=lambda msg: self._voiceProgressSignal.emit(msg),
                )
                self._voiceTranscribeDone.emit(
                    True,
                    f"Transcribed {len(turns)} turn(s) into note",
                    updated_content,
                )
            except Exception as exc:
                self._voiceTranscribeDone.emit(False, str(exc), "")

        threading.Thread(target=_worker, daemon=True).start()

    @Slot(str, str, str)
    def renameSpeaker(self, audio_rel_path: str, speaker_key: str, new_name: str) -> None:
        if not audio_rel_path or not speaker_key or not new_name.strip():
            return
        try:
            updated = self.voice_pipeline.set_speaker_label(
                audio_rel_path,
                speaker_key,
                new_name,
                note_rel_path=self._current_note_path or None,
            )
            if updated is not None:
                self._current_note_content = updated
                self._trigger_background_file_index(self._current_note_path)
            self._refresh_note_metadata(self._current_note_content)
            self.currentNoteChanged.emit()
            self.toastRequested.emit(f"Renamed {speaker_key} → {new_name.strip()}", False)
        except Exception as exc:
            self.toastRequested.emit(f"Rename failed: {exc}", True)

    @Slot(float)
    def _handle_voice_level(self, level: float) -> None:
        self._audio_level = level
        self.audioLevelChanged.emit()

    @Slot(float)
    def _handle_voice_elapsed(self, elapsed: float) -> None:
        self._recording_elapsed = elapsed
        self.recordingElapsedChanged.emit()

    @Slot(str)
    def _handle_voice_progress(self, msg: str) -> None:
        self._voice_status = msg
        self.voiceStateChanged.emit()

    @Slot(bool, str, str)
    def _handle_voice_transcribe_done(self, ok: bool, message: str, updated_content: str) -> None:
        self._transcribing_file = ""
        self._voice_status = ""
        self.voiceStateChanged.emit()
        if ok and updated_content:
            self._current_note_content = updated_content
            self._refresh_note_metadata(updated_content)
            self.currentNoteChanged.emit()
            if self._current_note_path:
                self._trigger_background_file_index(self._current_note_path)
        self.toastRequested.emit(message, not ok)

    # ---------------- Settings ----------------
    @Property("QVariantMap", notify=settingsChanged)
    def settings(self) -> dict:
        return self.config.to_dict()

    @Slot("QVariantMap")
    def updateSettings(self, patch: dict) -> None:
        old_vault = self.config.vault_path
        old_db = self.config.db_path

        merged = self.config.to_dict()
        merged.update(patch)
        self.config = AppConfig.from_dict(merged)
        self.config.save()

        # Apply Material You theme immediately
        self.theme.apply(self.config.seed_color, self.config.dark_mode)

        # Reconfigure LLM & Embedder
        self.llm_manager.reconfigure(
            server_bin=self.config.llama_server_bin,
            model_path=self.config.llm_model_path,
            port=self.config.llm_port,
            gpu_layers=self.config.llm_gpu_layers,
            ctx_size=self.config.llm_ctx_size,
            threads=self.config.llm_threads,
        )
        self.chat_service.temperature = self.config.llm_temperature
        self.embedder.reconfigure(
            server_bin=self.config.llama_server_bin,
            model_path=self.config.embed_model_path,
            port=self.config.embed_port,
            gpu_layers=self.config.embed_gpu_layers,
            threads=self.config.embed_threads,
        )

        # Reconfigure DB / Vault if paths changed
        if self.config.db_path != old_db:
            self.db = Database(self.config.db_path)
            self.todo_service = TodoService(self.db)
            self.indexer.db = self.db
            self.retriever.db = self.db
            self.sync_server.db = self.db
            self.sync_server.todo_service = self.todo_service
            self.voice_pipeline.db = self.db

        if self.config.vault_path != old_vault:
            self.vault = Vault(self.config.vault_path)
            self.vault.ensure_welcome_note()
            self.indexer.vault = self.vault
            self.voice_pipeline.vault = self.vault
            self.watcher.restart(self.config.vault_path)
            self.refreshVault()
            if self._notes:
                self.openNote(self._notes[0]["rel_path"], 0)
            self._trigger_background_vault_index()

        self.voice_pipeline.config = self.config

        # Reconfigure P2P Sync Server
        _ok, msg = self.sync_server.reconfigure(
            enabled=self.config.sync_enabled,
            port=self.config.sync_port,
            shared_token=self.config.sync_token,
        )
        self._sync_server_status = msg
        self.syncStatusChanged.emit()

        self._input_devices = list_input_devices()
        self.settingsChanged.emit()
        self.refreshTodos()
        self.toastRequested.emit("Settings saved", False)

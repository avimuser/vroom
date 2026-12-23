# Inline Todos & Peer-to-Peer Sync

## 1. Inline `@TODO` Syntax

Todos live in the unified SQLite database with both a globally unique `uuid` and a human-friendly `display_id` (e.g., `T-101`).

When referenced in a Markdown note, `vroom` writes:

```markdown
@TODO[id:T-101](Fix RAG indexing)
```

- Typing `@TODO(` opens an inline Material 3 autocomplete popup filtered against SQLite todos.
- The popup always includes a **"Create new todo"** option that inserts the todo into SQLite (auto-tagged with the note's project folder, or `NULL` if at the vault root) and inserts the formatted reference.
- Clicking/activating a `@TODO[id:...](...)` reference lets you toggle completion or jump to the Todo Manager.

---

## 2. Peer-to-Peer Todo Sync API

Sync is **optional** and syncs **todos only** (notes, audio files, and RAG embeddings remain strictly local).

Each `vroom` instance runs a lightweight HTTP JSON server on its configured local port (default `8765`, disabled if port is `0`).

### Endpoints

- **`GET /api/v1/health`**
  - Response: `200 OK` `{ "status": "ok", "app": "vroom", "device_id": "<uuid>" }`
- **`POST /api/v1/todos/sync`**
  - Optional header: `Authorization: Bearer <shared_token>` (enforced if a shared token is configured in Settings).
  - Request body:
    ```json
    {
      "device_id": "device-a",
      "since": "2026-12-24T00:00:00Z",
      "todos": [
        {
          "uuid": "550e8400-e29b-41d4-a716-446655440000",
          "display_id": "T-101",
          "title": "Fix RAG indexing",
          "completed": false,
          "project": "vroom",
          "created_at": "2026-12-23T10:00:00Z",
          "updated_at": "2026-12-24T01:30:00Z",
          "deleted_at": null
        }
      ]
    }
    ```
  - Response body:
    ```json
    {
      "device_id": "device-b",
      "server_time": "2026-12-24T01:35:00Z",
      "merged_count": 1,
      "todos": [ ... ]
    }
    ```

### Last-Write-Wins Merge Rules

1. Records are matched by `uuid`.
2. If the incoming record is unknown locally, insert it (re-assigning a fresh local `display_id` only if `display_id` already collides with a different `uuid`).
3. If `incoming.updated_at > local.updated_at`, overwrite `title`, `completed`, `project`, `updated_at`, and `deleted_at`.
4. If `incoming.updated_at == local.updated_at`, break ties deterministically: non-null `deleted_at` wins over active, then `completed = 1` wins over `0`.
5. Deletions are represented via `deleted_at` tombstones so deletes propagate cleanly across peers.

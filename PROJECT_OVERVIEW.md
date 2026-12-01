# Reel Organizer (`reelkb`) — Overview

**What it is:** A personal, local-first tool that turns your saved Instagram
Reels into a searchable knowledge base. A host-side Playwright crawler collects
saved-reel shortcodes; each reel is then walked through an async pipeline
(download → transcribe → reason) that stores a video, a transcript, and an
LLM-generated "knowledge card" in SQLite, which a FastAPI backend exposes for
listing and keyword search. A React/Vite frontend is scaffolded on top.

**Status:** Early / Phase 0–1. The ingestion→download→transcribe→reason spine
and keyword search work end-to-end. Much of `ARCHITECTURE.md` (OCR, vision/VLM,
embeddings, semantic/hybrid search, RAG chat, concept graph) is **designed and
schema'd but not yet implemented in the pipeline.** 29 unit/integration tests pass.

## Modules
| Module | Responsibility | Depends on (internal) | State |
|---|---|---|---|
| `ingest/login.py` | One-time headed Playwright login; persists an IG browser profile | `reelkb.config` | implemented |
| `ingest/crawl.py` | Scroll Saved→Reels, extract shortcodes, insert reels, enqueue `download` | `config`, `db`, `reels`, `pipeline.queue`, `ingest.extract` | implemented |
| `ingest/extract.py` | Regex shortcodes out of `/reel/…` hrefs | — | implemented |
| `reelkb/config.py` | Env-var config surface (DB/Redis/Ollama/Whisper/paths) | — | implemented |
| `reelkb/db.py` | SQLite connection (dict rows, JSON columns, WAL) + schema apply | `db/schema.sql` | implemented |
| `reelkb/reels.py` | Reels repository + **status state machine** (`STATUS_TO_STAGE`) | `db` | implemented |
| `reelkb/pipeline/queue.py` | Enqueue a stage job onto its RQ queue (retry/backoff) | `config` | implemented |
| `reelkb/pipeline/runner.py` | `run_stage`: set status → run stage → chain next / mark done / record failure | `db`, `reels`, all stage modules, `queue` | implemented |
| `reelkb/pipeline/download.py` | yt-dlp fetch + IG-only URL guard + metadata parse | `config`, `reels` | implemented |
| `reelkb/pipeline/transcribe.py` | ffmpeg → faster-whisper → `reel_transcripts` | `config`, `reels` | implemented |
| `reelkb/pipeline/reason.py` | Ollama LLM → schema-constrained knowledge card + tags | `ollama_client`, `reels` | implemented |
| `reelkb/pipeline/requeue.py` | Re-enqueue non-terminal reels at their current stage | `db`, `queue`, `reels` | implemented |
| `reelkb/ollama_client.py` | `chat_json`: POST `/api/chat` with JSON-schema `format` | `config` | implemented |
| `reelkb/search.py` | SQLite FTS5 keyword search over knowledge cards | — | implemented (keyword only) |
| `reelkb/seed.py` | Synthesize an ffmpeg test video, insert reel, enqueue `transcribe` (skips download) | `config`, `db`, `queue`, `reels` | implemented |
| `reelkb/api/main.py` | FastAPI: `/reels`, `/reels/{id}`, `/search`, `/stats`, `POST /reels/{id}/notes` | `db`, `search` | implemented (subset of designed API) |
| `frontend/` | React + Vite SPA | (calls API) | scaffolded |
| OCR / vision / embedding / hybrid-search / chat / graph | — | — | **planned only** (in docs + schema, no code) |

## Flow
`ingest.crawl` → insert `reels` row (`queued`) → enqueue **download** → RQ worker
runs `runner.run_stage`:
**download** (yt-dlp → video+metadata) → **transcribe** (ffmpeg → whisper →
transcript) → **reason** (Ollama → knowledge card + tags) → status `done`.

Each stage is a separate RQ job; on success the runner enqueues the next stage,
on the last stage it marks `done`, on any exception it calls `record_failure`
(status `failed`, `last_error`, `retry_count++`) and re-raises for RQ's retry.
The `reels.status` column *is* the resumability mechanism — `requeue` re-enqueues
anything not `done`/`failed` at its current stage. `seed.py` shortcuts the crawl
and download by generating a local video and enqueuing straight at `transcribe`.
The API reads the resulting rows; `search.py` runs SQLite FTS5 over the cards.

## Working dependencies (what must be running)
- **SQLite file** (`DATABASE_PATH`, default `data/reelkb.db`) — the single source
  of truth for reels, transcripts, cards, tags. Created on first connect; schema
  from `db/schema.sql`. One writer at a time; never shared concurrently between
  host processes and containers.
- **Redis** — RQ job queues (`download`, `transcribe`, `reason`). Required for
  any pipeline processing and for the crawler/seed to enqueue. Compose service.
- **RQ worker process** — must be running (`make worker` / compose `worker`) or
  jobs sit in Redis unprocessed.
- **Ollama server** — required **only for the `reason` stage**. Host-native at
  `localhost:11434` (macOS, for Metal GPU); containers reach it via
  `host.docker.internal`. Needs the `qwen2.5:7b` model pulled.
- **`ffmpeg` binary** — shelled out to by `transcribe.py` (audio extract) and
  `seed.py` (make test video). Must be on PATH.
- **faster-whisper model** — downloaded on first transcribe (`WHISPER_MODEL`, default `small`).
- **Instagram logged-in session** — a persisted Playwright profile
  (`ingest.login`) with outbound reach to instagram.com; required only for the
  real `crawl`/`download` path (not for `seed`). yt-dlp enforces an
  instagram.com-only URL guard.
- **Config (env / `.env.example`):** `DATABASE_PATH`, `REDIS_URL`,
  `OLLAMA_BASE_URL`, `OLLAMA_LLM_MODEL`, `WHISPER_MODEL`, `DATA_DIR`,
  `IG_USERNAME`, `IG_PROFILE_DIR`.

## How to run
- `make up` — start Redis (compose). *(Full stack incl. api+worker is
  also defined in `docker-compose.yml`.)*
- `make venv && make install` — Python 3.12 venv + editable install with dev deps.
- Apply schema: `reelkb.db.apply_schema` (each test does this on its own temporary SQLite file).
- `make seed` — enqueue a synthetic reel at the transcribe stage (no Instagram needed).
- `make worker` — RQ worker draining `download transcribe reason`.
- `make api` — FastAPI at `:8000` (`/reels`, `/search`, `/stats`, …).
- `make test` — pytest (29 tests, no services needed).
- Real ingestion: `python -m ingest.login` once, then `python -m ingest.crawl`.
- **Note:** the `reason` stage will error unless an Ollama server with the model
  is reachable; `download`/real crawl need a live IG session.

## Doc vs. reality gaps
- `ARCHITECTURE.md` describes a 5-phase system (OCR, VLM vision, embeddings,
  hybrid/semantic search, RAG chat, concept graph, collections). **Only Phase
  0–1 is coded:** pipeline `CHAIN = [download, transcribe, reason]`; no ocr /
  vision / embedding stages exist.
- The `status` CHECK constraint and schema include `ocr`, `vision`, `embedding` and
  tables (`embeddings` with BLOB vectors and no index yet, `reel_ocr_text`, `reel_visual_notes`,
  `concept_edges`, `collections`, `chat_messages`) that **no code writes to yet.**
- Search is **keyword-only** (`search.py` → SQLite FTS5). The semantic/vector
  and hybrid-fusion legs described in §6 are not implemented.
- API implements a **subset** of the designed endpoints (no `/sync`, `/chat`,
  `/graph`, `/similar`, `/duplicates`, collections).

---
*Generated by the `explaining-a-codebase` skill — code verified against
commit state on 2026-07-07. Re-verify before relying on any "planned" item.*

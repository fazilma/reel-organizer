# Reel KB

## System Overview

Turn your saved Instagram Reels into a searchable personal knowledge base — fully local, open-source models only.

A Playwright crawler (your own logged-in session) collects saved reels; each one flows through a resumable pipeline — **download** (yt-dlp) → **transcribe** (faster-whisper) → **reason** (local LLM via Ollama, producing a structured "knowledge card") — into a local SQLite file, searchable via full-text search from a FastAPI backend and a minimal React UI.

- **Design & rationale:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Module-by-module tour & current status:** [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)

## Prerequisites (macOS)

- Docker Desktop (Redis runs in Compose; the database is a local SQLite file, `data/reelkb.db`)
- Python 3.12+
- `ffmpeg` (`brew install ffmpeg`)
- [Ollama](https://ollama.com) running **natively on the host** (not in Docker — containers can't use the Apple Silicon GPU): `brew install ollama`, then `ollama pull qwen2.5:7b`
- Node.js (frontend only)

## Quickstart (no Instagram needed)

```bash
# infra
make up                      # redis
make venv && make install    # python venv + deps

# one-time: apply the schema to the main database
.venv/bin/python -c "from reelkb.db import get_conn, apply_schema; c = get_conn(); apply_schema(c)"

# end-to-end smoke test with a synthetic video (no Instagram)
make seed                    # enqueue a generated test reel
make worker                  # terminal A: drain the pipeline (download/transcribe/reason)
make api                     # terminal B: FastAPI on :8000

curl "localhost:8000/search?q=redis"
cd frontend && npm install && npm run dev   # UI on :5173
```

Config lives in `.env` (copy from [.env.example](.env.example)).

## Real Instagram ingestion

```bash
# set IG_USERNAME in .env first
.venv/bin/python -m ingest.login            # one-time headed login (2FA etc.)
.venv/bin/python -m ingest.crawl --max-new 10
```

Heads-up: automating your own saved-reels collection is against Instagram's ToS — throttled and randomized here, but a risk you accept (see ARCHITECTURE.md §9).

## Operating rule (host vs. containers)

`docker-compose.yml` also defines containerized `api`/`worker` services. Stored video paths are written by whichever process downloaded them, so **run the pipeline in one mode at a time**: everything on the host (`make worker` / `make api`), or crawl on the host with the containers stopped, then start the containers to process. Host processes and containers must never use the SQLite file at the same time (its locking doesn't work across Docker Desktop's VM boundary). Don't mix — see the comment in [docker-compose.yml](docker-compose.yml).

## Tests

```bash
make test    # 29 tests; each test uses its own temporary SQLite file, no services needed
```

## Subdirectories & System Boundaries

- [ingest](./ingest/README.md) - host-side Playwright login and Saved-reels crawl; inserts `reels` rows and enqueues the `download` stage.
- [reelkb](./reelkb/README.md) - core package: config, SQLite helpers, `reels` data access, keyword search, Ollama client, seed script.
  - [reelkb/pipeline](./reelkb/pipeline/README.md) - RQ stage chain `download` -> `transcribe` -> `reason`, plus the `requeue` CLI.
  - [reelkb/api](./reelkb/api/README.md) - FastAPI service: `/reels`, `/reels/{id}`, `/search`, `/stats`, `POST /reels/{id}/notes`.
- [db](./db/README.md) - `schema.sql`, the single idempotent SQLite DDL (13 tables plus the FTS5 search index and its sync triggers).
- [frontend](./frontend/README.md) - Vite + React UI; read-only GETs to the API through the `/api` dev proxy.
- `tests/` - pytest suite; each test gets a fresh temporary SQLite file (no contract file).

## Global Invariants

- `reels.status` (a `CHECK`-constrained column in `db/schema.sql`) is the resumability state. `reelkb.pipeline.runner.run_stage` advances it; `reelkb.reels.STATUS_TO_STAGE` maps `queued`, `downloading`, `transcribing`, `reasoning` back to a stage for `requeue`. The values `ocr`, `vision`, `embedding` are allowed in the schema, but no code sets them yet.
- `reels.shortcode` is unique; `reelkb.reels.insert_reel` does `ON CONFLICT DO NOTHING`, so re-crawling only enqueues new reels.
- Only Instagram hosts reach yt-dlp: `reelkb.pipeline.download.validate_instagram_url` enforces `ALLOWED_HOSTS` before any download.
- `db/schema.sql` must stay idempotent and additive (`IF NOT EXISTS`); there is no migration tool.
- Stored `video_path` values are written by whichever process downloaded them (host or container). Run the pipeline in one mode at a time, and never let host processes and containers use the SQLite file concurrently (see the comment in `docker-compose.yml`).
- Ollama runs natively on the host; containers reach it via `OLLAMA_BASE_URL=http://host.docker.internal:11434`.
- The frontend's `/api` proxy targets port 8000, the port `make api` and `docker-compose.yml` use.

## Global Side Effects

- SQLite file (`DATABASE_PATH`, default `data/reelkb.db`, WAL mode): all persistent state.
- Redis (`REDIS_URL`): RQ queues `download`, `transcribe`, `reason`.
- Network: Playwright and yt-dlp against `instagram.com`; HTTP POST to Ollama `/api/chat`.
- Disk: media under `DATA_DIR/reels/<shortcode>/`; browser session in `IG_PROFILE_DIR` (both git-ignored).
- Subprocess: `ffmpeg` (transcription audio extraction, seed video).

## System Verification

- Run: `make test` (pytest; no services needed).
- Frontend: `cd frontend && npm run lint && npm run build`.

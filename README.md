# Reel KB

Turn your saved Instagram Reels into a searchable personal knowledge base — fully local, open-source models only.

A Playwright crawler (your own logged-in session) collects saved reels; each one flows through a resumable pipeline — **download** (yt-dlp) → **transcribe** (faster-whisper) → **reason** (local LLM via Ollama, producing a structured "knowledge card") — into Postgres, searchable via full-text search from a FastAPI backend and a minimal React UI.

- **Design & rationale:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Module-by-module tour & current status:** [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)

## Prerequisites (macOS)

- Docker Desktop (Postgres + Redis run in Compose)
- Python 3.12+
- `ffmpeg` (`brew install ffmpeg`)
- [Ollama](https://ollama.com) running **natively on the host** (not in Docker — containers can't use the Apple Silicon GPU): `brew install ollama`, then `ollama pull qwen2.5:7b`
- Node.js (frontend only)

## Quickstart (no Instagram needed)

```bash
# infra
make up                      # postgres (pgvector) + redis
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

`docker-compose.yml` also defines containerized `api`/`worker` services. Stored video paths are written by whichever process downloaded them, so **run the pipeline in one mode at a time**: everything on the host (`make worker` / `make api`), or crawl on host + all processing in containers. Don't mix — see the comment in [docker-compose.yml](docker-compose.yml).

## Tests

```bash
make test    # 28 tests; needs postgres+redis up (uses the reelkb_test database)
```

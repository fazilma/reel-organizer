# reelkb

## Overview

The core Python package for the Reel KB. It contains environment config,
SQLite access helpers, the `reels` table data-access layer, keyword search,
an Ollama JSON-chat client, and an Instagram-free seed script. Two
subpackages build on these modules: the HTTP API and the RQ processing
pipeline.

## Interface

- [api](./api/README.md) - FastAPI app (`reelkb.api.main:app`) with endpoints
  `GET /reels`, `GET /reels/{reel_id}`, `GET /search`, `GET /stats`, and
  `POST /reels/{reel_id}/notes`.
- [pipeline](./pipeline/README.md) - RQ stage chain
  `download` -> `transcribe` -> `reason` (`runner.run_stage`,
  `queue.enqueue_stage`) and the `requeue` CLI.
- `config.py` - calls `load_dotenv()` at import, then exposes `REDIS_URL`,
  `OLLAMA_BASE_URL`, `OLLAMA_LLM_MODEL` (default `qwen2.5:7b`), `WHISPER_MODEL`
  (default `small`), `DATA_DIR` (`Path`, default `./data`), `IG_USERNAME`, and
  `IG_PROFILE_DIR`.
- `db.py:get_conn(path=None)` - `sqlite3.connect` returning dict rows. Columns
  declared `JSON` decode to Python objects; Python lists are stored as JSON and
  datetimes as ISO text. Turns on `foreign_keys` and WAL mode, with a 30 s busy
  timeout. The path comes from the argument, then `DATABASE_PATH`, then
  `data/reelkb.db`; its directory is created if missing.
- `db.py:apply_schema(conn, schema_path="db/schema.sql")` - runs the schema
  file (resolved relative to the repo root) with `executescript`, which commits.
- `reels.py` - data access for the `reels` table:
  - `insert_reel(conn, shortcode, instagram_url)` returns the new id, or
    `None` if the shortcode already exists.
  - `get_reel(conn, reel_id)` returns the row.
  - `set_status(conn, reel_id, status)` updates the status.
  - `record_failure(conn, reel_id, error)` marks the reel failed.
  - `update_reel_media(conn, reel_id, **fields)` updates media fields.
  - `unfinished_reels(conn)` returns reels whose status is not `done` or
    `failed`.
  - `STATUS_TO_STAGE` maps each status to the stage that resumes it.
- `search.py:keyword_search(conn, q, limit=20)` - SQLite FTS5 search over
  `knowledge_cards_fts` (porter-stemmed `title` and `detailed_summary`), ranked
  by `bm25` (returned as a higher-is-better `rank`) and joined with `reels`.
  Every word of `q` is quoted, so all words must match and FTS5 operators in
  user input are treated as plain words.
- `ollama_client.py:chat_json(prompt, schema, model=None)` - non-streaming
  Ollama `/api/chat` call. It sends `format=schema` and `temperature 0.2`, and
  returns the parsed JSON message content.
- `seed.py:main()` - `python -m reelkb.seed` / `make seed`. Inserts a synthetic
  `SEED<hex>` reel, generates a 5 s test video with ffmpeg
  (`make_sample_video`), and enqueues the `transcribe` stage.

## Invariants

- `update_reel_media` accepts only `_MEDIA_FIELDS`: `video_path`,
  `thumbnail_path`, `caption`, `hashtags`, `creator_username`, `posted_at`,
  `duration_seconds`, and `raw_metadata`. Any other key raises `ValueError`.
  This allow-list keeps the dynamically built `SET` clause safe. A
  non-string `raw_metadata` is JSON-encoded before the write.
- `insert_reel` is idempotent on `shortcode` (`ON CONFLICT (shortcode) DO NOTHING`).
- Every `reels.py` write helper commits before it returns.
- `keyword_search` returns `[]` for a query with no word characters and does
  not touch the database.
- `chat_json` raises on non-2xx responses (`raise_for_status`). Its timeout is
  600 s.
- `seed.main` skips the `download` stage on purpose. It enqueues `transcribe`
  directly, so no Instagram access is needed.

## Side Effects

- `config` reads `.env` into the process environment at import time.
- SQLite: `reels.py` reads and writes the `reels` table. `search.py` reads
  `knowledge_cards` and `reels`. `apply_schema` runs DDL from `db/schema.sql`.
- Network: `chat_json` sends an HTTP POST to `OLLAMA_BASE_URL`.
- Disk and subprocess: `seed.make_sample_video` runs `ffmpeg` and writes
  `DATA_DIR/reels/<shortcode>/video.mp4`.
- Redis: `seed.main` enqueues an RQ job through `reelkb.pipeline.queue.enqueue_stage`.

## Verification

- Run: `make test` (`.venv/bin/pytest -v`). The tests need no running
  services: `tests/conftest.py` gives each test its own temporary SQLite file
  and points `DATABASE_PATH` at it.

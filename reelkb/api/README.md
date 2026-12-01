# reelkb.api

## Overview

Read-mostly FastAPI HTTP service over the SQLite knowledge base. It lists and
inspects reels, runs keyword search over knowledge cards, reports per-status
counts, and accepts user notes. It does not enqueue pipeline work.

Run locally with `make api` (`uvicorn reelkb.api.main:app --reload --port 8000`).

## Interface

- `main.py:app` - `FastAPI(title="Reel KB")` application object.
- `GET /reels` (`list_reels`) - query `status` (optional, exact match) and
  `limit` (`Query(50, ge=1, le=200)`); returns rows from `reels` ordered by
  `created_at DESC, rowid DESC` (newest first).
- `GET /reels/{reel_id}` (`reel_detail`) - returns
  `{"reel", "card", "transcript"}`; `card` (from `knowledge_cards`) and
  `transcript` (from `reel_transcripts`) are `null` when absent. 404
  `"reel not found"` if the reel does not exist.
- `GET /search` (`search`) - query `q` (default `""`); delegates to
  `reelkb.search.keyword_search`.
- `GET /stats` (`stats`) - returns `{"counts": {status: n}, "total": int}`.
- `POST /reels/{reel_id}/notes` (`add_note`) - body `NoteIn {body: str}`;
  returns the inserted note (`id, reel_id, body, created_at`) with status 201.
  404 `"reel not found"` if the reel does not exist.
- `main.py:db` - FastAPI dependency yielding a `reelkb.db.get_conn()`
  connection per request.
- `main.py:_jsonable` - stringifies the `id` and `reel_id` keys of a row.

## Invariants

- Every request opens its own connection through `db()` and closes it in a
  `finally` block.
- Response rows pass through `_jsonable`, so `id` and `reel_id` are always
  strings.
- `add_note` checks that the reel exists before inserting; a missing reel
  returns 404 and writes nothing.
- `GET /reels` caps `limit` at 200 (FastAPI rejects values outside 1..200).

## Side Effects

- Reads the `reels`, `knowledge_cards`, and `reel_transcripts` tables.
- `POST /reels/{reel_id}/notes` inserts into `notes` and commits. This is the
  only write in this package.
- Opens a SQLite connection per request using `DATABASE_PATH`
  (see `reelkb.db.get_conn`).

## Verification

- Run: `.venv/bin/pytest -v tests/test_api.py` (or `make test` for the full suite)

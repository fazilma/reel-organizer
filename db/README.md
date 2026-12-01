# db

## Overview

SQLite DDL for the reelkb knowledge base. `schema.sql` is the single source of
truth for the database structure: one row per saved Instagram reel (`reels`),
the per-stage pipeline outputs hanging off it (transcript, OCR, visual notes,
knowledge card, embeddings), a tag graph, user collections and notes, and chat
history. It is applied by `apply_schema()` in [`reelkb/db.py`](../reelkb/db.py),
which resolves the path relative to the repository root and runs the whole file
with `executescript`.

## Interface

- `schema.sql` - the only file; consumed by `reelkb.db.apply_schema(conn, schema_path="db/schema.sql")`.
- `reels.status`: `TEXT` with a `CHECK` limiting it to `queued`, `downloading`, `transcribing`, `ocr`, `vision`, `reasoning`, `embedding`, `done`, `failed`.
- Tables:

| Table | Key | Purpose |
| --- | --- | --- |
| `reels` | `id TEXT` (default `lower(hex(randomblob(16)))`), `shortcode` UNIQUE | Reel metadata, file paths, pipeline `status`, `retry_count`, `last_error` |
| `reel_transcripts` | `reel_id` | One transcript per reel (`language`, `full_text`, `segments` JSON) |
| `reel_ocr_text` | `id INTEGER` | OCR text per frame (`frame_ts`) |
| `reel_visual_notes` | `id INTEGER` | Vision description and `content_flags` (JSON) per frame |
| `knowledge_cards` | `reel_id` | One reasoned summary card per reel, scores, `card_json` |
| `knowledge_cards_fts` | FTS5 virtual table | Full-text index of `title` and `detailed_summary` (`porter unicode61` tokenizer), with `reel_id` stored unindexed |
| `tags` | `id INTEGER`, `name` UNIQUE | Tag vocabulary with a required `type` |
| `reel_tags` | (`reel_id`, `tag_id`) | Reel-to-tag link with `weight` (default 1.0) |
| `embeddings` | `id INTEGER` | Text chunks (`source`, `chunk_index`, `source_text`) with a `vector` BLOB |
| `concept_edges` | (`tag_a_id`, `tag_b_id`) | Undirected tag co-occurrence graph |
| `collections` | `id INTEGER` | Named user collections |
| `collection_reels` | (`collection_id`, `reel_id`) | Collection membership |
| `notes` | `id INTEGER` | Free-text user notes on a reel |
| `chat_messages` | `id INTEGER` | Chat turns by `session_id`, `role`, `content`, `cited_reel_ids` (JSON) |

- Triggers: `knowledge_cards_ai`, `knowledge_cards_au`, `knowledge_cards_ad` keep `knowledge_cards_fts` in step with inserts, updates (including upserts), and deletes on `knowledge_cards`.

## Invariants

- Idempotent: every statement uses `IF NOT EXISTS`. Re-applying must not raise (asserted by `tests/test_db.py`). Keep new DDL idempotent.
- Additive only: re-applying never alters existing tables, so column changes to an existing database need a manual migration; there is no migration tool.
- Columns declared `JSON` hold JSON text. `reelkb.db.get_conn` decodes them to Python objects on read and stores Python lists as JSON, so code reads `hashtags` as a list and `card_json` as a dict.
- Timestamps are `TEXT` from `CURRENT_TIMESTAMP` (UTC, second resolution). `reelkb.reels` sets `updated_at` on every write; nothing in the schema maintains it.
- `reels.shortcode` is unique and not null; `reels.status` defaults to `queued` and must pass the `CHECK`.
- `reel_transcripts` and `knowledge_cards` are keyed by `reel_id`: at most one per reel.
- `knowledge_cards_fts` must only be written by the triggers; write to `knowledge_cards` instead.
- `concept_edges` stores each tag pair once, ordered by `CHECK (tag_a_id < tag_b_id)`.
- Foreign keys and `ON DELETE CASCADE` are enforced only because `get_conn` runs `PRAGMA foreign_keys = ON`; a connection opened another way does not enforce them. Deleting a `reels` row cascades to all reel-owned tables (and, through the delete trigger, to `knowledge_cards_fts`). Deleting a `tags` row cascades to `reel_tags` but is blocked by `concept_edges` references (no cascade there).
- `embeddings.vector` is a raw BLOB with no similarity index (marked `shortcut:` in the file); vector search needs an extension such as sqlite-vec.

## Side Effects

- Applying the file creates all tables, the FTS5 table, and the triggers in the target database file.
- `apply_schema()` uses `executescript`, which commits any pending transaction first.

## Verification

- Run: `make test` (pytest). `tests/conftest.py` gives each test a fresh temporary SQLite file with this schema applied. `tests/test_db.py` checks that all 13 tables exist and that applying the schema twice does not raise; `tests/test_search.py` covers the FTS5 triggers.

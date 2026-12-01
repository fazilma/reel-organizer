-- SQLite schema. Idempotent: safe to re-apply (IF NOT EXISTS everywhere).
-- Columns declared JSON are decoded to Python objects by reelkb.db.get_conn.

CREATE TABLE IF NOT EXISTS reels (
  id               TEXT PRIMARY KEY DEFAULT (lower(hex(randomblob(16)))),
  shortcode        TEXT UNIQUE NOT NULL,
  instagram_url    TEXT NOT NULL,
  creator_username TEXT,
  caption          TEXT,
  hashtags         JSON,
  posted_at        TEXT,
  saved_at         TEXT,
  duration_seconds NUMERIC,
  video_path       TEXT,
  thumbnail_path   TEXT,
  raw_metadata     JSON,
  status           TEXT NOT NULL DEFAULT 'queued' CHECK (status IN (
    'queued','downloading','transcribing','ocr','vision',
    'reasoning','embedding','done','failed'
  )),
  retry_count      INTEGER NOT NULL DEFAULT 0,
  last_error       TEXT,
  created_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reel_transcripts (
  reel_id   TEXT PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  language  TEXT,
  full_text TEXT,
  segments  JSON
);

CREATE TABLE IF NOT EXISTS reel_ocr_text (
  id       INTEGER PRIMARY KEY,
  reel_id  TEXT REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts NUMERIC,
  text     TEXT
);

CREATE TABLE IF NOT EXISTS reel_visual_notes (
  id            INTEGER PRIMARY KEY,
  reel_id       TEXT REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts      NUMERIC,
  description   TEXT,
  content_flags JSON
);

CREATE TABLE IF NOT EXISTS knowledge_cards (
  reel_id                 TEXT PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  title                   TEXT,
  one_line_summary        TEXT,
  detailed_summary        TEXT,
  main_topic              TEXT,
  content_type            TEXT,
  difficulty_level        TEXT,
  educational_value       INTEGER,
  entertainment_value     INTEGER,
  confidence_score        NUMERIC,
  evergreen_score         NUMERIC,
  usefulness_score        NUMERIC,
  watch_again_probability NUMERIC,
  why_saved_guess         TEXT,
  card_json               JSON
);

-- Full-text index over cards, kept in sync by the triggers below.
CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_cards_fts USING fts5(
  reel_id UNINDEXED, title, detailed_summary, tokenize = 'porter unicode61'
);

CREATE TRIGGER IF NOT EXISTS knowledge_cards_ai AFTER INSERT ON knowledge_cards BEGIN
  INSERT INTO knowledge_cards_fts (reel_id, title, detailed_summary)
  VALUES (new.reel_id, new.title, new.detailed_summary);
END;

CREATE TRIGGER IF NOT EXISTS knowledge_cards_au AFTER UPDATE ON knowledge_cards BEGIN
  DELETE FROM knowledge_cards_fts WHERE reel_id = old.reel_id;
  INSERT INTO knowledge_cards_fts (reel_id, title, detailed_summary)
  VALUES (new.reel_id, new.title, new.detailed_summary);
END;

CREATE TRIGGER IF NOT EXISTS knowledge_cards_ad AFTER DELETE ON knowledge_cards BEGIN
  DELETE FROM knowledge_cards_fts WHERE reel_id = old.reel_id;
END;

CREATE TABLE IF NOT EXISTS tags (
  id   INTEGER PRIMARY KEY,
  name TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reel_tags (
  reel_id TEXT REFERENCES reels(id) ON DELETE CASCADE,
  tag_id  INTEGER REFERENCES tags(id) ON DELETE CASCADE,
  weight  NUMERIC DEFAULT 1.0,
  PRIMARY KEY (reel_id, tag_id)
);

-- shortcut: vector stored as a raw BLOB with no ANN index; add sqlite-vec when Phase 2 embeddings land.
CREATE TABLE IF NOT EXISTS embeddings (
  id          INTEGER PRIMARY KEY,
  reel_id     TEXT REFERENCES reels(id) ON DELETE CASCADE,
  source      TEXT,
  chunk_index INTEGER DEFAULT 0,
  source_text TEXT,
  vector      BLOB
);

CREATE TABLE IF NOT EXISTS concept_edges (
  tag_a_id INTEGER REFERENCES tags(id),
  tag_b_id INTEGER REFERENCES tags(id),
  co_occurrence_count INTEGER DEFAULT 1,
  weight NUMERIC,
  PRIMARY KEY (tag_a_id, tag_b_id),
  CHECK (tag_a_id < tag_b_id)
);

CREATE TABLE IF NOT EXISTS collections (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS collection_reels (
  collection_id INTEGER REFERENCES collections(id) ON DELETE CASCADE,
  reel_id TEXT REFERENCES reels(id) ON DELETE CASCADE,
  added_at TEXT DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (collection_id, reel_id)
);

CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY,
  reel_id TEXT REFERENCES reels(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY,
  session_id TEXT NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  cited_reel_ids JSON,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

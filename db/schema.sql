CREATE EXTENSION IF NOT EXISTS vector;

DO $$ BEGIN
  CREATE TYPE reel_status AS ENUM (
    'queued','downloading','transcribing','ocr','vision',
    'reasoning','embedding','done','failed'
  );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

CREATE TABLE IF NOT EXISTS reels (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  shortcode        TEXT UNIQUE NOT NULL,
  instagram_url    TEXT NOT NULL,
  creator_username TEXT,
  caption          TEXT,
  hashtags         TEXT[],
  posted_at        TIMESTAMPTZ,
  saved_at         TIMESTAMPTZ,
  duration_seconds NUMERIC,
  video_path       TEXT,
  thumbnail_path   TEXT,
  raw_metadata     JSONB,
  status           reel_status NOT NULL DEFAULT 'queued',
  retry_count      INT NOT NULL DEFAULT 0,
  last_error       TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reel_transcripts (
  reel_id   UUID PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  language  TEXT,
  full_text TEXT,
  segments  JSONB
);

CREATE TABLE IF NOT EXISTS reel_ocr_text (
  id       BIGSERIAL PRIMARY KEY,
  reel_id  UUID REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts NUMERIC,
  text     TEXT
);

CREATE TABLE IF NOT EXISTS reel_visual_notes (
  id            BIGSERIAL PRIMARY KEY,
  reel_id       UUID REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts      NUMERIC,
  description   TEXT,
  content_flags TEXT[]
);

CREATE TABLE IF NOT EXISTS knowledge_cards (
  reel_id                 UUID PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  title                   TEXT,
  one_line_summary        TEXT,
  detailed_summary        TEXT,
  main_topic              TEXT,
  content_type            TEXT,
  difficulty_level        TEXT,
  educational_value       SMALLINT,
  entertainment_value     SMALLINT,
  confidence_score        NUMERIC,
  evergreen_score         NUMERIC,
  usefulness_score        NUMERIC,
  watch_again_probability NUMERIC,
  why_saved_guess         TEXT,
  card_json               JSONB,
  search_vector tsvector GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(title,'') || ' ' || coalesce(detailed_summary,''))
  ) STORED
);
CREATE INDEX IF NOT EXISTS knowledge_cards_search_idx
  ON knowledge_cards USING GIN (search_vector);

CREATE TABLE IF NOT EXISTS tags (
  id   BIGSERIAL PRIMARY KEY,
  name TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reel_tags (
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  tag_id  BIGINT REFERENCES tags(id) ON DELETE CASCADE,
  weight  NUMERIC DEFAULT 1.0,
  PRIMARY KEY (reel_id, tag_id)
);

CREATE TABLE IF NOT EXISTS embeddings (
  id          BIGSERIAL PRIMARY KEY,
  reel_id     UUID REFERENCES reels(id) ON DELETE CASCADE,
  source      TEXT,
  chunk_index INT DEFAULT 0,
  source_text TEXT,
  vector      vector(768)
);
CREATE INDEX IF NOT EXISTS embeddings_vector_idx
  ON embeddings USING hnsw (vector vector_cosine_ops);

CREATE TABLE IF NOT EXISTS concept_edges (
  tag_a_id BIGINT REFERENCES tags(id),
  tag_b_id BIGINT REFERENCES tags(id),
  co_occurrence_count INT DEFAULT 1,
  weight NUMERIC,
  PRIMARY KEY (tag_a_id, tag_b_id),
  CHECK (tag_a_id < tag_b_id)
);

CREATE TABLE IF NOT EXISTS collections (
  id BIGSERIAL PRIMARY KEY,
  name TEXT NOT NULL,
  description TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS collection_reels (
  collection_id BIGINT REFERENCES collections(id) ON DELETE CASCADE,
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  added_at TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (collection_id, reel_id)
);

CREATE TABLE IF NOT EXISTS notes (
  id BIGSERIAL PRIMARY KEY,
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chat_messages (
  id BIGSERIAL PRIMARY KEY,
  session_id UUID NOT NULL,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  cited_reel_ids UUID[],
  created_at TIMESTAMPTZ DEFAULT now()
);

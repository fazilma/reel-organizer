# Reel Organizer — AI-Powered Personal Knowledge Base for Instagram Saved Reels

**Scope:** Personal, single-user, local-first tool with a documented cloud-deployment path. Open-source/self-hosted AI models by default. Ingestion via browser automation against your own logged-in Instagram session.

> **Update (2026-12-01): the database is now SQLite, not Postgres.** The sections below still describe the original Postgres + pgvector design. What changed: tables and columns are the same; `tsvector`/GIN search became an FTS5 table (`knowledge_cards_fts`, porter stemming, `bm25` ranking) kept in sync by triggers; the `reel_status` enum became a `CHECK` constraint; JSONB and array columns became JSON text; `embeddings.vector` is a BLOB until Phase 2 adds sqlite-vec (the vector option from the original single-process design); the Postgres container is gone. Trade-off: SQLite allows one writer at a time, and host processes and containers must not use the database file concurrently. See [db/README.md](db/README.md).

---

## 0. Design Principles (from requirements → decisions)

| Requirement | Decision |
|---|---|
| Easiest to implement | Python everywhere; one database; no message broker beyond Redis |
| Reliability over novelty | Postgres (30 years of production hardening) over trendy vector DBs; RQ over hand-rolled orchestration |
| Open-source first | Ollama-served local LLM/VLM/embeddings, faster-whisper, EasyOCR — zero per-reel API cost |
| Minimize ops complexity | One `docker-compose.yml`, one relational store (Postgres+pgvector) instead of Postgres+Pinecone+Neo4j+Elasticsearch |
| Minimize API cost | Fully local inference; the only network calls are to Instagram itself during ingestion |
| Local + cloud | Same containers run on a laptop or a VM; only the `.env` and maybe the Ollama backend change |

---

## 1. System Architecture

```
                         ┌─────────────────────────┐
                         │   Your Instagram acct    │
                         │   (logged-in session)    │
                         └────────────┬─────────────┘
                                      │ Playwright (scroll Saved → Reels)
                                      ▼
                         ┌─────────────────────────┐
                         │   Ingestion Service       │  extracts: url, shortcode,
                         │  (Playwright + yt-dlp)    │  caption, hashtags, creator,
                         └────────────┬─────────────┘  posted_at → enqueues job
                                      ▼
                    ┌───────────────────────────────────┐
                    │              Redis                  │  RQ queues:
                    │        (job queue + cache)          │  ingest → transcribe →
                    └────────────────┬────────────────────┘  ocr → vision → reason →
                                      │                       embed
                                      ▼
      ┌────────────────────────────────────────────────────────────┐
      │                     Worker Pool (RQ workers)                 │
      │  ┌────────────┐ ┌─────────┐ ┌────────┐ ┌────────┐ ┌───────┐ │
      │  │ faster-    │ │ EasyOCR │ │ Ollama │ │ Ollama │ │ Ollama │ │
      │  │ whisper    │ │ (key    │ │  VLM   │ │  LLM   │ │ embed  │ │
      │  │ (audio)    │ │ frames) │ │(scene) │ │(reason)│ │ model  │ │
      │  └────────────┘ └─────────┘ └────────┘ └────────┘ └───────┘ │
      └───────────────────────────────┬──────────────────────────────┘
                                       ▼
                         ┌─────────────────────────────┐
                         │   Postgres + pgvector          │
                         │  reels · transcripts · ocr      │
                         │  knowledge_cards · tags          │
                         │  embeddings · concept_edges       │
                         │  collections · notes · chat        │
                         └────────────┬───────────────────┘
                                       ▲  read/write
                                       │
                         ┌─────────────┴───────────────┐
                         │        FastAPI backend          │
                         │  REST + hybrid search + RAG chat  │
                         └────────────┬───────────────────┘
                                       │ JSON/HTTP
                                       ▼
                         ┌─────────────────────────────┐
                         │     React (Vite) frontend       │
                         │  browse · timeline · chat · graph │
                         └─────────────────────────────┘
```

**Process placement (macOS vs Linux):** two components deliberately run *outside* Docker on macOS:
- **Ollama** runs natively on the host. Docker containers on macOS cannot access the Apple Silicon GPU (Metal), so a containerized Ollama would do CPU-only inference — a large slowdown for VLM/LLM stages. Containers reach it at `http://host.docker.internal:11434`. On a Linux/cloud VM, Ollama moves into Compose with NVIDIA GPU passthrough; only the `OLLAMA_BASE_URL` env var changes.
- **The Playwright ingestion script** runs as a host-side Python script, not a container: the first login needs a headed browser you can interact with (2FA, checkpoints), and a headless-in-container browser presents a more bot-like fingerprint to Instagram. It writes to the same Postgres and Redis the containers use.

Everything else (Postgres, Redis, API, workers, frontend) is Docker Compose.

**Why a modular monolith over microservices:** at personal scale (100–10,000 reels), the bottleneck is GPU/CPU-bound AI inference, not request concurrency. Splitting each pipeline stage into a separately-deployed microservice adds network hops, service discovery, and deployment surface without buying anything — a single worker pool consuming from typed Redis queues gets the same "process stages independently, scale each independently if needed" property (`rq worker --queue vision` can be scaled to N processes) without the operational tax. Revisit only if this becomes a multi-tenant product (see §15 roadmap).

**Why Postgres+pgvector as the only database** instead of Postgres + a dedicated vector DB (Qdrant/Milvus/Pinecone) + a graph DB (Neo4j) + a search engine (Elasticsearch):
- pgvector's HNSW index (available since pgvector 0.5+) gives sub-50ms ANN search comfortably up to hundreds of thousands of vectors — far beyond this project's 10k-reel ceiling.
- Postgres full-text search (`tsvector`/`GIN`) covers keyword search with BM25-like ranking (`ts_rank_cd`) natively.
- A simple edge table + recursive CTEs covers the knowledge graph's traversal needs (2–3 hop "related concepts" queries) — Neo4j's advantage (deep multi-hop graph algorithms, Cypher) isn't needed here.
- One database means one connection pool, one backup routine, one thing to run, and transactional consistency between a reel's metadata, its tags, and its embeddings (no dual-write problem).
- **Trade-off accepted:** if the graph gets very deep/complex (thousands of edges, community detection, PageRank-style analysis) or reel count grows past ~500k, a dedicated vector DB or graph DB would out-perform this. Not a concern at documented scale.

---

## 2. Technology Evaluation and Recommendations

| Concern | Chosen | Alternatives considered | Why chosen | Complexity |
|---|---|---|---|---|
| Language | Python | Node.js/TypeScript, Go | Every required capability (Whisper, OCR, VLMs, Playwright, embeddings) has first-class, actively-maintained Python bindings; a polyglot stack would mean gluing Python AI services to a Node backend for no benefit | Low |
| Ingestion | Playwright (own session) | instaloader/unofficial API, official GDPR export | User's explicit choice. Full automation of a personal task on one's own account; more resilient to Instagram's frontend changes than raw HTTP scraping because it drives a real browser, at the cost of being slower and needing a persisted authenticated browser profile | Medium |
| Video download | yt-dlp | Playwright network interception, manual save | Purpose-built, actively maintained, handles Instagram's CDN URL signing/expiry already | Low |
| Relational store | Postgres | MySQL, SQLite | Native `pgvector` + strong `tsvector` FTS + JSONB for flexible knowledge-card fields, in one engine | Low |
| Vector search | pgvector (HNSW) | Qdrant, Milvus, Chroma, FAISS | Avoids a second database entirely; performance is sufficient at this scale (see §1) | Low |
| Job queue | Redis + RQ | Celery, Postgres-based queue (e.g. `pgqueue`), Kafka | RQ is a thin, easy-to-debug layer over Redis (a few hundred lines of code you can actually read); Celery adds configuration surface (brokers, result backends, routing) this project doesn't need; Kafka is built for throughput this project will never approach | Low |
| Transcription | faster-whisper | openai-whisper, whisper.cpp, paid Whisper API | CTranslate2 backend gives 4x+ speedup and lower memory than the reference implementation on identical hardware, still fully local and free | Low |
| OCR | EasyOCR | Tesseract, PaddleOCR, VLM-as-OCR | Meaningfully better accuracy on stylized/colored reel text overlays than Tesseract in practice, pure-Python install (no separate binary dependency). Note: the VLM stage also reads on-screen text; if VLM OCR quality proves sufficient in Phase 2, the dedicated EasyOCR stage can be dropped as a simplification | Low |
| Visual understanding | One local VLM via Ollama (`qwen2.5vl`, or `llama3.2-vision` / `minicpm-v`) | Separate specialized models (YOLO for objects, a logo-detection model, a chart-parsing model) | A single VLM prompted well ("describe the scene, list visible objects/logos/products, note if this is code/a chart/a screenshot") replaces 3–4 specialized pipelines with one model and one prompt-engineering surface — much lower complexity for equivalent personal-use accuracy | Medium |
| Reasoning/knowledge cards | Local LLM via Ollama, JSON-schema-constrained output | Paid LLM API (GPT-4o/Claude), fine-tuned small model | Meets the "open-source first" requirement directly; modern 7–14B instruct models (Llama 3.1, Qwen2.5) are strong enough at structured extraction/summarization for this task | Medium |
| Embeddings | Local embedding model via Ollama (e.g. `nomic-embed-text`) | OpenAI/Cohere embedding API, sentence-transformers in-process | Local and free; `nomic-embed-text` is competitive with paid options on retrieval benchmarks at this dimension/size | Low |
| Backend API | FastAPI | Flask, Django REST Framework | Async-native (matters for streaming chat responses and concurrent DB/queue calls), automatic OpenAPI docs, minimal boilerplate | Low |
| Frontend | React (Vite) SPA | Server-rendered (Jinja2+HTMX), Next.js | The UX surface (chat, timeline, graph explorer, drag-into-collections) benefits from real client-side state and componentization; Next.js's SSR/routing machinery isn't needed for a single-user local app, so plain Vite avoids that overhead | Medium |
| Orchestration | Docker Compose | Kubernetes, bare-metal processes | One file, one command, identical locally and on a single cloud VM; Kubernetes is unjustifiable operational overhead for one user | Low |

---

## 3. Database Design

All tables live in one Postgres database (`reelkb`). Simplified DDL (illustrative, not exhaustive on indexes/constraints):

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TYPE reel_status AS ENUM (
  'queued','downloading','transcribing','ocr','vision',
  'reasoning','embedding','done','failed'
);

CREATE TABLE reels (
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

CREATE TABLE reel_transcripts (
  reel_id   UUID PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  language  TEXT,
  full_text TEXT,
  segments  JSONB   -- [{start, end, text}, ...]
);

CREATE TABLE reel_ocr_text (
  id             BIGSERIAL PRIMARY KEY,
  reel_id        UUID REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts       NUMERIC,
  text           TEXT
);

CREATE TABLE reel_visual_notes (
  id             BIGSERIAL PRIMARY KEY,
  reel_id        UUID REFERENCES reels(id) ON DELETE CASCADE,
  frame_ts       NUMERIC,
  description    TEXT,      -- raw VLM output for this key frame
  content_flags  TEXT[]     -- e.g. {'code','chart','screenshot','logo:nike'}
);

CREATE TABLE knowledge_cards (
  reel_id               UUID PRIMARY KEY REFERENCES reels(id) ON DELETE CASCADE,
  title                 TEXT,
  one_line_summary      TEXT,
  detailed_summary      TEXT,
  main_topic            TEXT,
  content_type          TEXT,   -- tutorial/review/meme/news/ad/opinion/motivational...
  difficulty_level      TEXT,
  educational_value     SMALLINT,  -- 0-10
  entertainment_value   SMALLINT,
  confidence_score      NUMERIC,
  evergreen_score       NUMERIC,
  usefulness_score      NUMERIC,
  watch_again_probability NUMERIC,
  why_saved_guess       TEXT,
  card_json             JSONB   -- full structured card incl. steps/resources/mistakes/etc.
);

CREATE TABLE tags (
  id   BIGSERIAL PRIMARY KEY,
  name TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL  -- technology/product/company/person/location/category/keyword
);

CREATE TABLE reel_tags (
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  tag_id  BIGINT REFERENCES tags(id) ON DELETE CASCADE,
  weight  NUMERIC DEFAULT 1.0,
  PRIMARY KEY (reel_id, tag_id)
);

CREATE TABLE embeddings (
  id           BIGSERIAL PRIMARY KEY,
  reel_id      UUID REFERENCES reels(id) ON DELETE CASCADE,
  source       TEXT,        -- 'card_summary' | 'transcript_chunk' | 'ocr_chunk'
  chunk_index  INT DEFAULT 0,
  source_text  TEXT,
  vector       vector(768)
);
CREATE INDEX ON embeddings USING hnsw (vector vector_cosine_ops);

CREATE TABLE concept_edges (
  tag_a_id BIGINT REFERENCES tags(id),
  tag_b_id BIGINT REFERENCES tags(id),
  co_occurrence_count INT DEFAULT 1,
  weight NUMERIC,
  PRIMARY KEY (tag_a_id, tag_b_id),
  CHECK (tag_a_id < tag_b_id)  -- canonical ordering: one row per undirected pair
);

CREATE TABLE collections (
  id BIGSERIAL PRIMARY KEY, name TEXT NOT NULL, description TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE collection_reels (
  collection_id BIGINT REFERENCES collections(id) ON DELETE CASCADE,
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  added_at TIMESTAMPTZ DEFAULT now(),
  PRIMARY KEY (collection_id, reel_id)
);

CREATE TABLE notes (
  id BIGSERIAL PRIMARY KEY,
  reel_id UUID REFERENCES reels(id) ON DELETE CASCADE,
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE chat_messages (
  id BIGSERIAL PRIMARY KEY,
  session_id UUID NOT NULL,
  role TEXT NOT NULL,          -- user/assistant
  content TEXT NOT NULL,
  cited_reel_ids UUID[],
  created_at TIMESTAMPTZ DEFAULT now()
);

-- full-text search
ALTER TABLE knowledge_cards ADD COLUMN search_vector tsvector
  GENERATED ALWAYS AS (
    to_tsvector('english', coalesce(title,'') || ' ' || coalesce(detailed_summary,''))
  ) STORED;
CREATE INDEX ON knowledge_cards USING GIN (search_vector);
```

**Why this shape:** the `status` column on `reels` *is* the resumability mechanism — a worker restart is just "find rows not in `done`/`failed`, re-enqueue at their current stage." `card_json` keeps the full, evolving knowledge-card schema flexible (JSONB) while promoting the handful of fields used for filtering/sorting/scoring to real columns for indexing. `concept_edges` is intentionally the simplest possible graph representation — a weighted adjacency list — because the only graph operations needed are "what's connected to X" and "shortest path/co-occurrence strength," both trivial with a recursive CTE.

---

## 4. Data Ingestion Pipeline

1. **Host-side script:** ingestion is a plain Python script run on the host (manually or via a scheduler), not a container — see §1 process placement.
2. **Authenticated session:** a persisted Playwright browser context (cookies/local storage saved to disk after one manual, headed login) is reused across runs — no credentials stored, just the session state, encrypted at rest (see §9).
3. **Collection crawl:** Playwright navigates to Saved → Reels, scrolls to load the full collection (or only new items since `last_crawled_at`), and extracts each reel's shortcode, permalink, and any metadata visible in the DOM.
4. **Enqueue:** for each new shortcode, insert a `reels` row (`status='queued'`) and push a job onto the `ingest` Redis queue.
5. **Download stage:** `yt-dlp` fetches the video + thumbnail to local disk (`/data/reels/{shortcode}/`); caption/hashtags/creator/post date are parsed from the page or yt-dlp's metadata output.
6. **Pacing:** requests are throttled with randomized delays and a daily cap to resemble human browsing and reduce (never eliminate) the risk of triggering anti-automation defenses — this is a personal tool operating on your own account's own data, not a scraping-at-scale service.
7. **Idempotency:** the `shortcode` unique constraint means re-running the crawl is safe — already-seen reels are skipped, so this can run on a schedule (e.g. nightly) as an incremental sync rather than a one-time import.
8. **Failure handling:** each stage transition is a separate RQ job; a failure sets `status='failed'` with `last_error`, increments `retry_count`, and RQ's retry-with-backoff re-attempts up to a configured limit before surfacing it in the `/stats` dashboard for manual inspection.

**Alternatives considered:** instaloader-style unofficial API calls are faster and don't need a browser, but are more likely to be pattern-matched and blocked, and don't render JS-driven UI the same way Instagram's actual frontend does. The official GDPR export was ruled out per your stated preference — it also only gives you metadata/links, not the ability to automate video retrieval.

---

## 5. AI Analysis Pipeline

Per reel, once downloaded, stages run in order (each a queue + worker, chained by enqueuing the next stage on success):

1. **Audio extraction + transcription** (ffmpeg → faster-whisper): produces `reel_transcripts` (full text + timestamped segments).
2. **Key-frame sampling** (ffmpeg + PySceneDetect): extracts frames at shot boundaries rather than fixed intervals, cutting VLM/OCR calls roughly 5-10x versus per-second sampling on typical Reels.
3. **OCR** (EasyOCR on each key frame): captures on-screen text (captions burned into video, code shown on screen, chart labels) → `reel_ocr_text`.
4. **Visual understanding** (Ollama VLM on each key frame, one structured prompt): asks the model to describe the scene, list visible objects/products/logos, and flag if the frame contains code/a chart/a screenshot → `reel_visual_notes`.
5. **Reasoning / knowledge card generation** (Ollama LLM, single call per reel): given transcript + OCR text + visual notes + caption + hashtags + creator, produces the full structured knowledge card as JSON validated against a fixed schema (title, summaries, topic/subtopics, categories, tags, technologies/products/companies/people/locations, actionable ideas, step-by-step instructions, resources/books/tools, code snippets, best practices, common mistakes, difficulty, educational/entertainment value, confidence, evergreen/usefulness scores, "why probably saved," watch-again probability, and content-type classification covering tutorial/review/ad/news/opinion/satire/motivational/entertainment).
6. **Tag extraction + graph update:** tags parsed out of the knowledge card are upserted into `tags`/`reel_tags`; every pair of tags co-occurring on the same reel increments (or inserts) a `concept_edges` row — this is the entire "knowledge graph builder," no separate graph-construction service needed.
7. **Embedding:** the card's title+summary and transcript (chunked) are embedded and stored in `embeddings`.

**Why one LLM call per reel for the whole card** rather than one call per field: fewer calls means lower latency and — even though it's local and free — less compounding of small per-call errors from re-deriving context each time; a single well-structured prompt with a JSON schema (using Ollama's structured-output/grammar support) keeps the fields mutually consistent (e.g., difficulty level agreeing with the actionable steps produced).

**Estimated complexity:** Medium-High — this is the largest single piece of implementation work, primarily prompt engineering and schema iteration on the reasoning step, plus tuning key-frame sampling density for the accuracy/cost trade-off (only "cost" here is wall-clock local compute time).

---

## 6. Search Architecture

Hybrid search, no separate search engine:

1. **Keyword leg:** Postgres FTS query against `knowledge_cards.search_vector` (and `reel_ocr_text`/`reel_transcripts` if the query looks quote-heavy/specific), ranked by `ts_rank_cd`.
2. **Semantic leg:** embed the query with the same local embedding model, ANN search via pgvector's HNSW index against `embeddings`, ranked by cosine similarity.
3. **Fusion:** combine both ranked lists with Reciprocal Rank Fusion (`score = Σ 1/(k + rank)`), which needs no score-scale calibration between the two very different scoring systems (BM25-ish vs. cosine) — simpler and more robust than trying to normalize and weight raw scores.
4. **Reasoning/chat layer (RAG):** for conversational queries ("I remember a reel where someone explained Docker networking"), the fused top-N candidates' knowledge cards are passed to the local LLM along with the question; the LLM answers in natural language and cites specific reels, rather than just returning a ranked list — this is what makes "chat with your knowledge base" possible on top of the same search primitives.
5. **Similarity/duplicates:** "find reels similar to this one" and duplicate detection both reuse the same `embeddings` table — a plain top-K cosine search seeded from a specific reel's own vector instead of a text query, with a high-similarity threshold (e.g. >0.95) flagging likely duplicates for review.

**Alternatives considered:** a dedicated search engine (Elasticsearch/Typesense) would offer more advanced text-ranking features, but Postgres FTS is sufficient at this corpus size (a few thousand documents, not millions) and avoids a second service with its own index-sync lifecycle.

---

## 7. API Design (FastAPI, REST + one streaming endpoint)

| Endpoint | Purpose |
|---|---|
| `POST /sync` | Trigger an incremental Instagram Saved-Reels crawl |
| `GET /reels` | List/filter reels (by status, tag, category, date range) |
| `GET /reels/{id}` | Full knowledge card + transcript + notes for one reel |
| `POST /reels/{id}/notes` | Add a personal note |
| `GET /search?q=...` | Hybrid search, returns ranked knowledge-card previews |
| `POST /chat` (SSE stream) | Conversational RAG over the knowledge base |
| `GET /tags`, `GET /categories` | Browse facets |
| `GET /graph/{tag}` | Concept-graph neighborhood for visualization |
| `GET /reels/{id}/similar` | Nearest-neighbor reels by embedding |
| `GET /duplicates` | Candidate duplicate pairs above similarity threshold |
| `POST /collections`, `POST /collections/{id}/reels` | Manage user collections |
| `GET /stats` | Pipeline health: queue depth, failures, throughput (for the ops/monitoring UI) |

Auth is a single local API key/bearer token checked by middleware — trivial for local-only use, and the same mechanism becomes the real auth boundary the moment this is exposed on a cloud VM (see §9).

---

## 8. UI/UX Design

- **Home/Dashboard:** recent reels, pipeline health at a glance, "on this day" resurfacing of old saves.
- **Search & Chat (unified view):** a search bar that doubles as a chat input — typed questions get a conversational answer with cited reel cards; short/keyword-like queries just show ranked results directly.
- **Browse:** facet-filterable grid by category/topic/tag; a **Timeline** view grouped by save date.
- **Reel detail page:** video (or thumbnail if you'd rather not re-embed video locally), full knowledge card, transcript, OCR text, notes, "similar reels," and an "add to collection" action.
- **Graph explorer:** force-directed visualization of `concept_edges` centered on a chosen tag, for serendipitous discovery ("what else connects to Redis?").
- **Collections:** user-curated groupings, exportable as a Markdown summary (satisfies "export summaries").
- **Duplicates:** a review queue surfacing high-similarity pairs so you can merge/delete.

**Why a unified search+chat bar** instead of separate pages: users don't reliably know in advance whether their query is a keyword lookup or a fuzzy recollection — letting the same input handle both (routed internally per §6) matches how people actually try to recall things ("something about... I think it was Redis?").

---

## 9. Security Considerations

- **Instagram session:** store the Playwright browser-context/cookie state encrypted at rest (e.g., OS keychain or an encrypted file with a key from an env var, not committed to disk in plaintext); treat it as equivalent to a password.
- **Scraping conduct:** this automates access to your *own* saved content on your *own* account — still, throttle and randomize timing to reduce (not guarantee-eliminate) risk of automated-behavior detection, and be aware this is against Instagram's Terms of Service, which is a risk you're accepting for personal convenience, not a security vulnerability to fix.
- **SSRF guard:** the ingestion endpoint must only ever accept `instagram.com`/`cdninstagram.com` URLs — never a user-suppliable arbitrary URL passed straight to `yt-dlp`.
- **Local-only by default:** bind the API/frontend to `127.0.0.1` (or the LAN interface only) unless deliberately deployed to the cloud.
- **Cloud exposure (if you go that route):** put a reverse proxy (Caddy/Traefik) in front with TLS, keep Postgres/Redis/Ollama on an internal Docker network with no published ports, and require the bearer-token auth from day one — "single user" doesn't mean "no auth" once it's on the public internet.
- **Third-party content:** reels may feature other people; since everything stays local/self-hosted by design, there's no incidental data-sharing with an external AI API to worry about — this is a real benefit of the open-source-first choice, not just a cost one.
- **Secrets:** `.env` file, git-ignored, `.env.example` committed instead.

---

## 10. Cost Optimization Strategy

- **Baseline cost is electricity, not API fees** — the entire pipeline is local models.
- **Key-frame sampling** (scene-detection, not fixed-interval) is the single biggest lever on both compute time and, if you ever flip to a paid VLM API, dollar cost — fewer frames sent per reel.
- **Process once:** a reel's `status='done'` state means it's never re-run; only a deliberate "reprocess" action (e.g., after upgrading the LLM/prompt version, tracked via a `pipeline_version` column) re-runs the reasoning stage.
- **Model sizing:** default to quantized 7-8B class models for the LLM/VLM (fit in 16GB RAM without a discrete GPU, slower but zero-cost); document the config flag to point Ollama at a bigger local model if you have a capable GPU.
- **Optional paid escape hatch:** because the reasoning/embedding/vision calls are each behind a thin internal interface (not hard-wired to Ollama's SDK), swapping in a paid API for just the reasoning step later is a config change, not a rewrite — useful if local model quality disappoints on a specific reel category.

---

## 11. Deployment Options

- **Local (primary):** `docker-compose up` for Postgres/Redis/API/workers/frontend, plus Ollama running natively on the host (Metal-accelerated on Apple Silicon — see §1 process placement); Postgres/Redis data and downloaded videos live in bind-mounted volumes for easy backup (`pg_dump`, and just copying the `/data/reels` directory).
- **Cloud (secondary, documented):** the same `docker-compose.yml` runs on a single VM (e.g., a $20–40/mo box with enough RAM for the quantized models, or a GPU box if you want faster processing); put it behind Caddy for TLS and the bearer-token auth from §9. If a full-time GPU box is too expensive for infrequent bulk processing, an alternative is keeping Postgres/Redis/API on a cheap always-on VM while renting a GPU instance (RunPod/Vast.ai) on demand purely to drain the AI-processing queue, then shutting it down.
- **Managed-service upgrade path:** if you ever want less database ops even in the cloud, swap self-hosted Postgres for a managed Postgres-with-pgvector provider (e.g., Neon, Supabase) with no application-code changes — just a connection string.

---

## 12. Local Development Setup

**Prerequisites (host):**
- Docker Desktop — a reasonably current version (Compose v2.20+; older 2021-era installs work but miss newer Compose features and pgvector-image conveniences — updating is recommended).
- Ollama installed natively (`brew install ollama`), with models pulled once: an instruct LLM (e.g. `qwen2.5:7b`), a VLM (e.g. `qwen2.5vl:7b`), and `nomic-embed-text`.
- Python 3.12+ on the host for the ingestion script (`playwright install chromium` after pip install).

```
docker-compose.yml     # postgres, redis, api, worker, frontend (vite dev server)
                        # (ollama is host-native on macOS; a commented-out ollama
                        #  service block is included for Linux/cloud use)
.env.example           # includes OLLAMA_BASE_URL=http://host.docker.internal:11434
Makefile               # make up / make logs / make seed / make test
ingest/                # host-side Playwright ingestion script (not containerized)
seed/                  # a handful of pre-downloaded sample reels + fixtures,
                        # so pipeline/API/frontend work can happen without
                        # touching real Instagram credentials at all
```

`make seed` loads sample reels directly into `reels` at `status='queued'` (skipping the Playwright step) so day-to-day feature development on the AI pipeline, search, and UI never depends on a live Instagram session.

---

## 13. Testing Strategy

- **Unit tests** per pipeline stage with mocked model outputs (e.g., a fixed transcript fed into the reasoning-stage prompt-builder, asserting the produced JSON matches the knowledge-card schema).
- **Schema validation tests:** every LLM-produced knowledge card is validated against a JSON Schema before being written to `card_json`; a fixed set of golden transcripts checked into the repo catches prompt-regression when the LLM/prompt changes.
- **Integration tests:** spin up ephemeral Postgres+Redis (testcontainers) to test the real hybrid-search query and the worker's status-transition/retry logic end-to-end.
- **API contract tests:** FastAPI's `TestClient` against every endpoint in §7.
- **Relevance evaluation:** a small hand-labeled set (~30-50 reels with known "correct" answers to sample natural-language queries) used to track search precision@k as the pipeline/prompts evolve — this is the test that actually matters for the product's core promise, and it's manual/human-graded rather than purely automated.
- **Scale/load test:** synthetic generation of ~10,000 fixture rows to confirm search latency and graph queries stay fast at the documented ceiling.

---

## 14. Monitoring and Observability

- **Structured JSON logs** per pipeline stage, correlated by `reel_id`, written to stdout (captured by Docker) — no need for a dedicated log aggregator at this scale; `docker compose logs -f worker | grep reel_id` is sufficient day-to-day.
- **`/stats` endpoint + dashboard panel:** queue depth per stage, failure count/rate, average per-stage processing time, total reels by status — this alone answers "is ingestion healthy" without extra infrastructure.
- **Optional, cloud-only:** Prometheus + Grafana via `docker-compose.prod.yml` if you want historical trend graphs once this is running unattended on a server; not warranted for local use where you can just look at the dashboard.
- **Failure surfacing:** reels stuck in `failed` past the retry limit show up in `/stats` with their `last_error`, so recovery is a manual "inspect and re-queue" action rather than silent data loss.

---

## 15. Roadmap: MVP → Production

| Phase | Scope | Outcome |
|---|---|---|
| 0 — Ingestion skeleton | Playwright crawl + yt-dlp download + `reels` table + status machine, no AI yet | Reels reliably land in Postgres with video files on disk |
| 1 — MVP | Transcription + a first-pass LLM summary/tags + Postgres FTS keyword search + minimal list/search UI | You can already type a keyword and find a reel — the core "never rewatch hundreds of reels" problem starts getting solved |
| 2 — Full knowledge cards | OCR + VLM scene understanding + complete knowledge-card schema + embeddings + hybrid semantic search | Fuzzy, meaning-based recall ("that reel about groundwater recharge") works |
| 3 — Knowledge base experience | Concept graph, chat/RAG interface, collections, notes, timeline/browse polish | Feels like an assistant over your saved knowledge, not a media list |
| 4 — Hardening | Duplicate detection, cloud deployment path, monitoring dashboard, reprocessing-on-model-upgrade, 10k-scale load testing, backups | Ready to run unattended long-term, locally or in the cloud |

Each phase is independently useful and shippable — you get value (better than "scroll and hope") after Phase 1, not only at the end.

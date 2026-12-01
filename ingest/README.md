# ingest

## Overview

Host-side Instagram ingestion. It drives a persistent Playwright Chromium
profile to scroll the user's Saved posts, extracts reel shortcodes from link
hrefs, inserts new reels into the SQLite database, and enqueues them on the `download`
pipeline stage. It is the only entry point that talks to Instagram's web UI.
`playwright` is a `dev` optional dependency in
[pyproject.toml](../pyproject.toml), not a runtime dependency.

## Interface

- `ingest.extract.extract_shortcodes(hrefs: list) -> list[str]`: pure function.
  Returns shortcodes matched by `REEL_RE` (`/reels?/([A-Za-z0-9_-]+)`),
  de-duplicated, in first-seen order. Falsy hrefs are skipped.
- `ingest.extract.REEL_RE`: compiled regex for `/reel/<code>` and `/reels/<code>`.
- `ingest.crawl.collect_shortcodes(max_new: int, headed: bool) -> list[str]`:
  opens `https://www.instagram.com/{IG_USERNAME}/saved/all-posts/` and scrolls up
  to `MAX_SCROLLS` (40) times. Returns at most `max_new` shortcodes.
- `ingest.crawl.main()`: CLI `python -m ingest.crawl [--max-new N] [--headed]`
  (default `--max-new 50`, headless). Prints `found N reels, queued M new`.
- `ingest.crawl.MAX_SCROLLS`: scroll cap (40).
- `ingest.login.main()`: CLI `python -m ingest.login`. Opens a headed browser on
  the Instagram login page and waits for Enter so the session is saved to
  `IG_PROFILE_DIR`.

## Invariants

- `crawl.collect_shortcodes` exits via `SystemExit` if `IG_USERNAME` is empty,
  or if the page redirects to `accounts/login` (run `ingest.login` first).
- Login and crawl share the same persistent profile, `reelkb.config.IG_PROFILE_DIR`
  (env `IG_PROFILE_DIR`, default `./.ig_profile`). That directory holds session
  cookies and is listed in `.gitignore` and `.dockerignore`.
- Reels are stored with URL `https://www.instagram.com/reel/{shortcode}/`.
- Only newly inserted reels are enqueued. `reelkb.reels.insert_reel` uses
  `ON CONFLICT (shortcode) DO NOTHING` and returns `None` for existing rows, so
  re-running the crawl is idempotent.
- `extract_shortcodes` keeps order and drops duplicates. `collect_shortcodes`
  also de-duplicates across scrolls.

## Side Effects

- Network: drives Chromium against `instagram.com` (`crawl`, `login`), with
  randomized 1.5 to 3.5 s waits between scrolls.
- Disk: reads and writes the Chromium persistent profile at `IG_PROFILE_DIR`.
- Database: `crawl.main` opens `reelkb.db.get_conn()` (`DATABASE_PATH`) and inserts
  rows into the `reels` table via `reelkb.reels.insert_reel`. Each insert commits.
- Queue: `crawl.main` calls `reelkb.pipeline.queue.enqueue_stage("download", reel_id)`
  (RQ on Redis) for each new reel.
- Interactive: `login.main` blocks on `input()` on stdin.

## Verification

- Run: `make test` (or `.venv/bin/pytest tests/test_extract.py -v`). Only
  `extract_shortcodes` is unit tested. `crawl` and `login` need a live Instagram
  session and have no automated tests.

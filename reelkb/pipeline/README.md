# reelkb.pipeline

## Overview

The RQ-based processing pipeline that turns a saved reel row into a
transcript and a knowledge card. Each reel moves through three stages in order,
`download` -> `transcribe` -> `reason`. Every stage runs as an RQ job on a queue
named after the stage. `runner.run_stage` executes one stage and enqueues the
next stage.

Start a worker with `make worker` (`rq worker download transcribe reason`).

## Interface

- `runner.py:run_stage(stage, reel_id)` - the RQ job entry point
  (`"reelkb.pipeline.runner.run_stage"`). Sets the stage status, runs the
  stage, then enqueues the next stage or marks the reel `done`.
- `runner.py:CHAIN` - `["download", "transcribe", "reason"]`.
- `runner.py:STATUS_FOR` - stage to status: `downloading`, `transcribing`,
  `reasoning`.
- `runner.py:STAGES` - stage name to stage function.
- `queue.py:get_queue(name)` - RQ `Queue` bound to `config.REDIS_URL`.
- `queue.py:enqueue_stage(stage, reel_id)` - enqueues `run_stage` on queue
  `stage` with `Retry(max=3, interval=[60, 300, 900])` and `job_timeout=1800`.
- `download.py:download_stage(conn, reel_id)` - fetches the reel with yt-dlp
  and stores its media metadata.
- `download.py:validate_instagram_url(url)` - raises `ValueError` unless the
  host is in `ALLOWED_HOSTS` (`instagram.com`, `www.instagram.com`).
- `download.py:extract_hashtags(caption)` - lowercased `#\w+` matches
  (`HASHTAG_RE`).
- `download.py:VIDEO_EXTS` - `.mp4`, `.mkv`, `.webm`, `.mov`.
- `transcribe.py:transcribe_stage(conn, reel_id)` - transcribes the reel's
  video with faster-whisper and upserts the result into `reel_transcripts`.
- `transcribe.py:get_model()` - lazily creates a process-wide
  `WhisperModel(WHISPER_MODEL, compute_type="int8")`.
- `transcribe.py:extract_audio(video_path, wav_path)` - runs ffmpeg to make
  16 kHz mono WAV.
- `reason.py:reason_stage(conn, reel_id)` - builds `PROMPT_TEMPLATE` from the
  creator, caption, hashtags, and transcript, calls
  `reelkb.ollama_client.chat_json` with `CARD_SCHEMA`, then calls `save_card`.
- `reason.py:save_card(conn, reel_id, card)` - upserts `knowledge_cards`,
  upserts `tags`, and links them in `reel_tags`.
- `reason.py:CARD_SCHEMA` - requires `title`, `one_line_summary`,
  `detailed_summary`, `main_topic`, `content_type`, and `tags`.
  `content_type` is one of `tutorial`, `review`, `meme`, `news`, `ad`,
  `opinion`, `motivational`, `entertainment`, `other`.
- `requeue.py:main()` - the `make requeue` / `python -m reelkb.pipeline.requeue`
  CLI. It re-enqueues every unfinished reel at the stage given by
  `reelkb.reels.STATUS_TO_STAGE`.

## Invariants

- Stage order is fixed by `CHAIN`. Only `run_stage` enqueues the next stage,
  and only after the current stage function returns without raising.
- On any stage exception, `run_stage` calls `conn.rollback()`, then
  `record_failure` (status `failed`, `last_error = repr(exc)`,
  `retry_count + 1`), and re-raises so RQ's `Retry` policy applies.
- `download_stage` must call `validate_instagram_url` before it downloads. It
  refuses any host outside `ALLOWED_HOSTS`.
- `download_stage` raises `RuntimeError` if yt-dlp produced no `video.*` file
  with an extension in `VIDEO_EXTS`.
- Transcript, card, and tag writes are upserts (`ON CONFLICT ... DO UPDATE` /
  `DO NOTHING`), so re-running a stage is idempotent per reel.
- `reason_stage` truncates the transcript to 8000 characters. It uses
  `"(no speech detected)"` when there is no transcript text.
- Tag names are stripped and lowercased, and empty names are skipped.
- `requeue.main` re-enqueues only statuses that are present in
  `STATUS_TO_STAGE` (`queued`, `downloading`, `transcribing`, `reasoning`).

## Side Effects

- Redis: `enqueue_stage` pushes jobs to RQ queues `download`, `transcribe`, and
  `reason` at `REDIS_URL`.
- SQLite: updates `reels` (status, media fields, failures) and upserts
  `reel_transcripts`, `knowledge_cards`, `tags`, and `reel_tags`.
- Network: `download_stage` downloads from Instagram via `yt_dlp.YoutubeDL`.
  `reason_stage` calls Ollama `POST {OLLAMA_BASE_URL}/api/chat` (600 s timeout).
- Disk: writes `video.<ext>` and the thumbnail under `DATA_DIR/reels/<shortcode>/`.
  `transcribe_stage` writes a temporary `.wav` next to the video and always
  deletes it in a `finally` block.
- Subprocess: `extract_audio` invokes `ffmpeg`.
- Memory: `get_model` caches the Whisper model in the module-global `_model`.

## Verification

- Run: `.venv/bin/pytest -v tests/test_runner.py tests/test_download.py tests/test_transcribe.py tests/test_reason.py` (or `make test`)

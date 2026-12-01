# src (Frontend Application Source)

## Overview

React 19 single-page UI for Reel KB. `main.jsx` mounts the `App` component,
which shows ingestion stats, a search box over saved reels, and a list of
recently processed reels. All data comes from the backend HTTP API under the
`/api` prefix (proxied by the Vite dev server; see
[`../vite.config.js`](../vite.config.js)).

## Interface

- `main.jsx`: entry point. Calls `ReactDOM.createRoot(document.getElementById("root")).render(...)`
  with `<App />` inside `React.StrictMode`. Loaded by `../index.html` as
  `/src/main.jsx`.
- `App.jsx` `App` (default export): the whole UI. Local state: `q`, `results`,
  `recent`, `stats`, `searched`. Inner handler `onSearch(e)` submits the search
  form.
- Backend endpoints consumed (served by `reelkb/api/main.py`):

  | Call in `App.jsx` | Backend route | Fields read from the response |
  | --- | --- | --- |
  | `fetch("/api/stats")` on mount | `GET /stats` | `total`, `counts` (object of status to count) |
  | `fetch("/api/reels?status=done&limit=20")` on mount | `GET /reels` | array items: `id`, `creator_username`, `shortcode`, `caption` |
  | `fetch("/api/search?q=...")` on submit | `GET /search` | array items: `id`, `title`, `content_type`, `one_line_summary`, `instagram_url` |

## Invariants

- Every request uses a relative `/api/...` URL. The UI depends on something
  (the Vite dev proxy, or an equivalent reverse proxy) stripping `/api` and
  forwarding to the backend.
- The search query is always passed through `encodeURIComponent(q)`.
- List rendering keys on `r.id`, so `/reels` and `/search` items must carry a
  unique `id`.
- `creator_username` and `caption` may be null: they fall back to `"unknown"`
  and `""`. Captions are truncated to 140 characters.
- Nothing in this directory handles fetch errors or non-JSON responses. A failed
  request leaves its state at the initial value (`null` / `[]`), or rejects
  unhandled inside `onSearch`.
- Instagram links open with `target="_blank" rel="noreferrer"`.

## Side Effects

- Network: two GET requests on mount (`/api/stats`, `/api/reels`) and one GET
  per search submit (`/api/search`). It is read-only: nothing in `src/` sends
  POST requests or writes data.
- DOM: mounts into `#root` in `../index.html`.

## Verification

- Run from `frontend/`: `npm run lint` (oxlint) and `npm run build` (vite).
  There is no test script or test suite.

# frontend (Reel KB Web UI)

## Overview

A Vite + React 19 single-page app that searches and browses the reels stored by
the Reel KB backend. It has no state of its own. All data comes from the FastAPI
service (`reelkb.api.main:app`, port 8000) through the `/api` proxy configured
in `vite.config.js`.

## Interface

- `package.json` scripts: `dev` (`vite`), `build` (`vite build`), `lint`
  (`oxlint`), `preview` (`vite preview`). Runtime dependencies: `react`,
  `react-dom`. Dev dependencies: `vite`, `@vitejs/plugin-react`, `oxlint`, and
  React type packages.
- `vite.config.js` (default export `defineConfig({...})`): enables the
  `@vitejs/plugin-react` plugin. `server.proxy["/api"]` forwards requests to
  `http://localhost:8000` and strips the `/api` prefix with
  `rewrite: (path) => path.replace(/^\/api/, "")`.
- `index.html`: HTML shell with `<div id="root">`. Loads `/src/main.jsx` as a
  module script and `/favicon.svg` as the icon.
- `.oxlintrc.json`: enables the `react` and `oxc` plugins.
  `react/rules-of-hooks` is `error` and `react/only-export-components` is
  `warn`.
- `public/`: static assets (`favicon.svg`, `icons.svg`). No code.
- Subdirectories:
  - [src](./src/README.md): the React application (`main.jsx`, `App`) and the
    backend endpoints it calls.

## Invariants

- The `/api` proxy in `vite.config.js` applies only to the Vite dev server
  (`npm run dev`). A built bundle (`dist/`) still sends requests to `/api/...`,
  so whatever serves the bundle must forward and strip `/api` the same way.
- The proxy target is hard-coded to `http://localhost:8000`, the port the
  `Makefile` uses for `uvicorn reelkb.api.main:app` and the port
  `docker-compose.yml` publishes.
- `package.json` sets `"type": "module"`, so config files are ES modules.
- `dist/` and `node_modules/` are build outputs and are git-ignored (in
  `frontend/.gitignore` and the repository `.gitignore` as `frontend/dist/`).

## Side Effects

- `npm run build` writes the production bundle to `dist/`.
- `npm run dev` starts a local dev server that proxies `/api/*` HTTP traffic to
  `localhost:8000`.
- At runtime the app only sends read-only GET requests to the backend. See
  [src](./src/README.md).

## Verification

- Run from `frontend/`: `npm run lint` and `npm run build`. No `test` script is
  defined in `package.json`.

## Notes (from the original Vite template README)

This project was scaffolded from the Vite React template: a minimal setup with
HMR and some Oxlint rules.

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react)
  (used here) uses [Oxc](https://oxc.rs). The alternative
  [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc)
  uses [SWC](https://swc.rs/).
- The React Compiler is not enabled because it slows down dev and build. To add
  it, see the [React Compiler installation docs](https://react.dev/learn/react-compiler/installation).
- For production use, the template recommends TypeScript with type-aware lint
  rules. See the
  [TS template](https://github.com/vitejs/vite/tree/main/packages/create-vite/template-react-ts).

# Knowledge-Graph RAG — front end

React + TypeScript + Vite single-page app for the Knowledge-Graph RAG project.
Three screens: **Knowledge Graph** (force-free radial layout of the resolved
entities, plus a Graph AI question panel), **Note** (a note's body beside scans
of the pages it came from), and **Upload Note** (drop PDFs, watch indexing
progress).

It talks to the FastAPI service in [`../backend`](../backend) — but it also
ships with an in-browser mock, so you can run the whole UI with no back end at
all. Start there.

## Requirements

| Tool | Version |
|------|---------|
| Node.js | 22 (per `.mise.toml`; newer works — 24 is what this was last run on) |
| pnpm | 10 (per `.mise.toml`; 11 works — the lockfile is v9 format) |

If you use [mise](https://mise.jdx.dev), `mise install` picks both up from
`.mise.toml`. Otherwise install Node and then `npm install -g pnpm`.

## Quick start (no back end needed)

```bash
pnpm install
pnpm dev
```

Open **http://localhost:8443**.

With no `.env.local` present the app runs against `src/api/mockBackend.ts` —
a seeded in-browser fake with its own sample graph and notes. Every screen is
usable: you can browse the graph, open notes, ask the Graph AI, and run a fake
upload end to end. Nothing is persisted.

## Running against the real back end

1. Start the back end first — see [`../backend/README.md`](../backend/README.md).
   It needs to be reachable at `http://localhost:8000`.

2. Create `.env.local` in this folder:

   ```
   VITE_API_BASE_URL=http://localhost:8000/api
   ```

   This file is gitignored, so it does not come with a clone — you have to
   create it.

3. `pnpm dev`, then open http://localhost:8443.

The graph will be empty until something has been indexed. Use **Upload Note** to
index a PDF, or check that the back end already has data:

```bash
curl http://localhost:8000/api/v1/resolved-entities
```

`404` means nothing is indexed yet — that is not an error, and the UI shows
"No notes yet".

## Environment variables

All optional. Put them in `.env.local`.

| Variable | Default | Effect |
|----------|---------|--------|
| `VITE_API_BASE_URL` | *(unset)* | Back-end base URL, e.g. `http://localhost:8000/api`. Unset ⇒ the mock is used. |
| `VITE_USE_MOCK_API` | `false` | `true` forces the mock even when a URL is set. Handy for UI work without a running server. |
| `VITE_JOB_POLL_INTERVAL_MS` | `1000` | How often the Upload page polls an indexing job. |
| `PORT` | `8443` | Dev/preview server port. See the CORS note below before changing it. |

## Scripts

| Command | What it does |
|---------|--------------|
| `pnpm dev` | Dev server with hot reload on :8443 |
| `pnpm build` | Production build into `dist/` (~370 KB, self-contained) |
| `pnpm preview` | Serve the built `dist/` locally |
| `pnpm exec tsc --noEmit` | Type-check. **There is no test suite** — this is the check to run. |
| `pnpm format` | Format with oxfmt |

## Project layout

```
src/
  App.tsx              screen switching + top nav
  components/
    KnowledgeGraph.tsx graph canvas, pan/zoom/drag, Graph AI panel
    NoteViewer.tsx     note body + source page scans
    OCRPipeline.tsx    upload, progress, review
  api/                 EVERYTHING network-related lives here
    types.ts           the shapes the UI renders
    backend.ts         the interface every page calls
    httpBackend.ts     real HTTP client
    mockBackend.ts     in-browser fake
    ragManifest.ts     translates the back end's vocabulary into the UI's
    graphModel.ts      radial tree layout, colours, node sizing
```

Components never call `fetch` directly — everything goes through `src/api/`.
The request/response contract is documented in
[`API_CONTRACT.md`](./API_CONTRACT.md).

> `AGENTS.md` and `CLAUDE.md` describe this app as it runs inside Figma Make,
> where a dev server is always running for you. For local development, follow
> this file instead.

## Troubleshooting

**`Port 8443 is already in use`** — the config sets `strictPort: true`, so Vite
fails rather than silently picking another port. Free the port, or run
`PORT=3000 pnpm dev`. If you change the port, read the next item.

**`blocked by CORS policy: No 'Access-Control-Allow-Origin' header`** — the back
end only accepts origins on its allowlist, which defaults to ports 3000, 5173
and 8443. Two things to know if you need to add one:

- `backend/.env` sets `RAG_ALLOWED_ORIGINS` explicitly, and that **overrides**
  the default in `backend/compose.yaml`. Edit the `.env`.
- Docker only reads `environment:` when it *creates* a container. Restarting is
  not enough — recreate it:
  ```bash
  docker compose -f backend/compose.yaml up -d --force-recreate api
  ```

**`Cannot find module 'react'`, or a dev server that won't start after a fresh
clone** — check whether `node_modules` has real content:

```bash
ls node_modules/react
```

If that directory exists but is *empty*, the install is broken. pnpm links
packages from `node_modules/.pnpm`, and those links are lost if the tree was
copied through a zip archive or a filesystem that does not preserve them.
`pnpm install` will report "Already up to date" because its lockfile state looks
intact. Force it:

```bash
rm -rf node_modules && pnpm install
```

**Graph loads but the AI panel returns "I couldn't answer that"** — question
answering runs an LLM over the indexed corpus via Ollama on the back-end host.
Check the back end's logs; a `409` means an indexing job is still running.

**Uploads rejected before sending** — the client mirrors the server's limits:
10 files per job, 50 MB each, and only `pdf png jpg jpeg heic`. These live in
`src/api/config.ts` and must stay in step with `backend/main.py`.

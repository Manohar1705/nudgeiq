# NudgeIQ frontend

React + TypeScript + Vite. It only talks to the NudgeIQ backend; it has no Supabase keys and needs
none. Needs Node.js 18 or newer.

    npm install
    npm run dev        # http://localhost:5173

Start the backend first (see `backend/README.md`). The dev server forwards `/api/*` to
`http://127.0.0.1:8000`, so no CORS setup is needed. If the backend is down the UI shows
"Backend not reachable".

## Pages

| Page | What it does |
|---|---|
| Configure | 7-step wizard: context, cohort, rewards, options, templates, variations, launch |
| Live | Decide for a customer, read the agent trace, simulate a reaction |
| Insights | Action, User and Uplift analytics |
| Admin | Add and manage customers, brands, products and promotions |

## Settings

Optional `frontend/.env` (see `.env.example`):

| Variable | Meaning | Default |
|---|---|---|
| `VITE_API_TARGET` | Backend the dev proxy forwards `/api` to | `http://127.0.0.1:8000` |
| `VITE_DEV_PORT` | Dev server port | `5173` |

## How the proxy works

`vite.config.ts` sends `/api/v1/*` to the backend **unchanged** (Admin endpoints) and strips the `/api`
prefix from everything else (`/api/campaigns` becomes `/campaigns`).

## How the wizard saves

- Steps 1-4 only change local state.
- Opening the templates step clones the live campaign into a **draft**. Variants are generated and
  approved on the draft, and approvals are saved immediately.
- **Launch** validates the draft and, only if there are no errors, makes it live, **replacing the
  running campaign**. Errors are listed on screen and nothing is activated.
- A rejected variant cannot be approved again; generate a new one.
- The cohort chosen in step 1 is not saved (the campaign has no target-cohort field).
- An unfinished wizard run leaves a draft behind; archive it with `POST /campaigns/{id}/archive`.

## Checks and deployment

    npm run typecheck
    npm run build      # type check, then a production build into dist/

`build` makes static files only; the `/api` proxy is dev-only. A deployed frontend needs a reverse
proxy (or host rewrite) in front of the backend with the same rule: `/api/v1/*` unchanged, every
other `/api/*` with `/api` removed. The commented-out `nginx.conf` strips `/api` from everything and
would break the Admin page, so do not copy it as it is.

## Known issues

- `src/api/client.ts` still has a `seedDemo` function that calls `/demo/seed`, which is disabled in
  the backend. Nothing uses it; it can be deleted.
- The Admin page and the wizard's context step call `fetch('/api/v1/...')` directly instead of going
  through `client.ts`.
- `Dockerfile` and `nginx.conf` are fully commented out.
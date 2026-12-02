# NudgeIQ

Decides which nudge (channel, timing, offer, message) to send each customer, learns from the
outcomes, and measures uplift against a holdout group. Guardrails are hard rules the learned policy
can never override, and no message is sent until a person approves it.

    nudgeiq/
    ├── backend/    FastAPI service (decisions, guardrails, learning, analytics, campaigns)
    └── frontend/   React + TypeScript + Vite UI

Storage is **Supabase** (hosted PostgreSQL). There is no Docker setup, no local database, and no
in-memory or JSON-file mode: the backend connects to Supabase when it starts and will not start
without `NUDGEIQ_DATABASE_URL`.

## Requirements

- Python 3.12 or newer (use the same version on every machine)
- Node.js 18 or newer, with npm
- A Supabase project (the free plan is enough)
- Redis, **only** if you turn on the background worker (scheduled sends or async outcomes). See
  "Background worker" below. Not needed for the normal run.

## 1. Set up Supabase (once)

1. Create a project at https://supabase.com and keep the database password.
2. Open **Connect** in the project dashboard and copy the **Session pooler** connection string
   (port `5432`). Use this one, not the direct connection (`db.<ref>.supabase.co`), which is
   IPv6-only on many networks.
3. Do **not** use the Transaction pooler (port `6543`). The backend keeps one long-lived
   connection and does not turn off prepared statements, which that pooler does not support.
4. Put it in `backend/.env` (next to `backend/.env.example`). If the password has special characters
   (`@ : / # ?`), URL-encode them (`@` becomes `%40`).

        NUDGEIQ_DATABASE_URL=postgresql://postgres.<project-id>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require

The tables are created for you the first time the backend connects (`app/repository/schema.sql`,
safe to repeat), and the first start also creates the live `target_cart` campaign. You do not need
to run anything in the Supabase SQL editor. To create the tables and the campaigns without starting
the server:

    cd backend
    python -m app.repository.init_db --seed

Notes:
- Never commit `backend/.env` (it is in `.gitignore`). If a real password was ever committed or
  pasted anywhere, reset it in Supabase under Project Settings, Database.
- Free Supabase projects pause after a period of inactivity. If the backend suddenly cannot
  connect, open the dashboard and restore the project.
- The tables are created in the `public` schema, which Supabase's Data API can expose. The backend
  connects as the `postgres` role (which ignores row level security), so turning **RLS on** for
  every table in the Table Editor costs nothing and blocks access through the public `anon` key.

## 2. Run it

Open two terminals.

**Terminal 1: backend**

macOS / Linux:

    cd backend
    python3 -m venv venv && source venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env          # then put your Supabase URL in it
    uvicorn app.api.main:app --reload --env-file .env

Windows (PowerShell):

    cd backend
    py -3.12 -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    copy .env.example .env
    uvicorn app.api.main:app --reload --env-file .env

Check: http://127.0.0.1:8000/health should answer with `"status": "ok"`; http://127.0.0.1:8000/docs lists
every endpoint. Run **one** uvicorn process only: the repository shares one database connection.

**Terminal 2: frontend**

    cd frontend
    npm install
    npm run dev

Open http://localhost:5173. The dev server forwards `/api/*` to the backend, so no CORS setup is
needed. If the backend is down the UI shows "Backend not reachable".

**Demo data.** The `POST /demo/seed` endpoint is switched off in `app/api/main.py` (it is commented
out), so add customers on the **Admin** page instead. Use `POST /events` or the Live page to run
decisions for them.

## Your data

Everything lives in your Supabase database, so it survives restarts. Look at it in the Supabase
Table Editor (tables such as `engine_customers`, `decisions`, `outcomes`, `engine_campaigns`,
`scheduled_sends`). To wipe it, truncate the tables there; there is no reset command for the live
database.

## Environment variables

Copy `backend/.env.example` to `backend/.env`, edit it, and start the server with
`uvicorn app.api.main:app --reload --env-file .env`. Variables already set in your shell take
priority over the file. Keep real keys and passwords out of the repository.

| Variable | Meaning | Default |
|---|---|---|
| `NUDGEIQ_DATABASE_URL` | Supabase (PostgreSQL) address. **Required** | none, start-up fails |
| `NUDGEIQ_LLM` | `mock`, `groq`, `gemini`, `openrouter` or `chain` | `mock` |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY` | Free keys for the provider you pick | unset |
| `NUDGEIQ_GROQ_MODEL` (and `_2`), `NUDGEIQ_GEMINI_MODEL`, `NUDGEIQ_OPENROUTER_MODEL` | Model names, copied from each console | unset |
| `NUDGEIQ_LLM_TIMEOUT` | Seconds to wait for the model | `60` |
| `NUDGEIQ_ENGINE` | `classic` (plain Python) or `graph` (LangGraph). Same decisions | `classic` |
| `NUDGEIQ_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
| `NUDGEIQ_CORS_ORIGINS` | Comma-separated browser origins allowed to call the API directly | unset (no CORS) |
| `NUDGEIQ_SEND_INLINE` | `1` = send the email straight from the API (needs the SMTP settings below). With `0`, sends are only logged | `0` (`1` in `.env.example`) |
| `NUDGEIQ_SMTP_USER`, `NUDGEIQ_SMTP_PASSWORD` | SMTP login. For Gmail use an App Password, not your login password | unset (emails are only logged) |
| `NUDGEIQ_SMTP_HOST`, `NUDGEIQ_SMTP_PORT` | SMTP server | `smtp.gmail.com`, `587` |
| `NUDGEIQ_EMAIL_FROM_NAME`, `NUDGEIQ_EMAIL_SUBJECT` | Sender name and subject of the email | `NudgeIQ`, `You left something in your cart` |
| `NUDGEIQ_SCHEDULED_SENDS` | `1` = store nudges and let the worker deliver them at their send time. Needs a worker, beat and Redis | `0` |
| `NUDGEIQ_ASYNC_OUTCOMES` | `1` = `POST /outcomes` answers 202 and the worker learns from it. Needs a worker, beat and Redis | `0` |
| `NUDGEIQ_REDIS_URL` | Redis for the worker. `redis://` or `rediss://` only; anything else stops start-up | `redis://localhost:6379/0` |
| `NUDGEIQ_DISPATCH_INTERVAL_SECONDS` | How often `beat` asks for due sends (5 or more) | `30` |
| `NUDGEIQ_SEND_MAX_LATE_MINUTES` | A send found later than this is skipped, not delivered | `120` |
| `NUDGEIQ_OUTCOME_SWEEP_GRACE_SECONDS` | Seconds a pending outcome waits before it is queued again (60 or more) | `600` |
| `NUDGEIQ_TEST_DSN` | Empty throwaway database for the PostgreSQL tests. **It gets wiped.** See "Tests" | unset |
| `NUDGEIQ_TEST_REDIS` | Spare Redis database for the one test that sends a real task | unset |

A wrong model setting (unknown provider, missing key, bad timeout) stops the server at start-up with a
clear message; it never silently falls back to the mock.

The frontend has its own optional `frontend/.env` (see `frontend/.env.example`):

| Variable | Meaning | Default |
|---|---|---|
| `VITE_API_TARGET` | Backend the dev proxy forwards `/api` to | `http://127.0.0.1:8000` |
| `VITE_DEV_PORT` | Dev server port | `5173` |

## The pages

| Page | What it does |
|---|---|
| Configure | 7-step wizard: context, cohort, rewards, options, templates, variations, launch |
| Live | Decide for a customer, read the agent trace, simulate a reaction (`POST /demo/respond`) |
| Insights | Action, User and Uplift analytics (`/insights/messages`, `/insights/guardrails`) |
| Admin | Add and manage customers, brands, products and promotions (`/api/v1/...`) |

How the wizard saves:
- Steps 1-4 only change local state.
- Opening the templates step clones the live campaign into a **draft**. Variants are generated and
  approved on the draft; approvals are saved immediately.
- **Launch** validates the draft and, only if there are no errors, makes it live, **replacing the
  running campaign**.
- A rejected variant cannot be approved again; generate a new one.
- LLM-written variants are always `pending` until a person approves them.
- An unfinished wizard run leaves a draft behind; archive it with `POST /campaigns/{id}/archive`.
- The cohort picked in step 1 is not saved (the campaign config has no target-cohort field).

## Known limits

- Guardrail hours are checked in UTC; one campaign is live at a time.
- Without `NUDGEIQ_SEND_INLINE=1` and SMTP settings, "sending" only writes a log line. With them, email
  goes out for real; SMS and push are still only logged.
- One shared database connection, so run one backend process.
- No login, so reviewers are not recorded.
- `POST /demo/seed` is disabled (see "Run it").

## Decision engine: classic or LangGraph

The decision flow (state, guardrails, propose, Master, message, dispatch) exists twice and must
behave the same:

- `classic`: `Orchestrator._decide_classic()`, the default.
- `graph`: the same flow as a LangGraph (`backend/app/graph/`), turned on with `NUDGEIQ_ENGINE=graph`.
  The diagram and design are in `docs/langgraph-design.md`.

The Live page's agent trace looks the same with either engine. Switching needs a server restart.
With `graph`, each decision also gets a per-node trace (timing, outcome, keys written):
`GET /decisions/{id}/trace`. See "Reading a decision's trace" below.
`tests/test_graph_engine.py` runs both engines on the same customers and seeds and requires identical
decisions, outcomes and learned values. Run it before you switch, and keep `classic` if it fails.
Outcomes (`record_outcome`) always use the plain code.

## Variant generation with an approval pause (LangGraph)

Besides `POST /campaigns/{id}/variants/generate`, there is a second way to draft variants that
stops for a person. It needs the `langgraph` package (already in `requirements.txt`) and is
available whatever `NUDGEIQ_ENGINE` says.

| Call | What it does |
|---|---|
| `POST /campaigns/{id}/variant-runs` body `{"template_id": "...", "count": 3}` | Asks the model, checks every draft, saves the good ones as PENDING, then waits. Returns the run with its variants and `"status": "awaiting_review"` |
| `GET /campaigns/{id}/variant-runs/{run_id}` | The run as it is now |
| `POST /campaigns/{id}/variant-runs/{run_id}/review` body `{"decisions": [{"variant_id": "...", "action": "approve", "note": "..."}]}` | Applies the decisions and finishes the run. `action` is `approve` or `reject` |

Nothing is approved until someone calls `review`. Variants you do not mention stay pending. Runs
are kept in memory, so after a restart use the ordinary approve and reject endpoints on the pending
variants. Design and picture: `docs/langgraph-design.md`. Test: `tests/test_variant_graph.py`.

### Reading a run's trace

Every run response has a `trace`: one entry per attempt of each node, in order, and an `error`
that is set only when the latest attempt failed.

    {"seq": 2, "node": "draft_variants", "attempt": 1, "status": "retry",
     "started_at": "2026-11-03T10:15:02.114+00:00", "duration_ms": 412.5,
     "wrote": [], "notes": [], "error": {"type": "LLMError", "message": "rate limited"}}

| Field | Meaning |
|---|---|
| `status` | `ok` finished; `paused` stopped at the approval pause (not a failure); `retry` failed, another attempt follows; `error` failed for good |
| `attempt` | 1, 2, ... The model call (`draft_variants`) is tried up to 2 times, only for model errors. No other node is retried |
| `wrote`, `notes` | The state keys the node returned, and the note it added to `steps`. Never the values themselves |
| `error` | Exception class and a message cut to 300 characters. Never a traceback |

After a review, `await_review` shows up twice: once `paused`, once `ok`. That is how LangGraph
resumes (the node starts again and gets the answer), not a duplicate.

Failures: a bad request is still 404 / 409 / 422 and a model failure is still 502. Anything else
(a bug, a lost database) is a `500` whose message names the node and the error type, for example
`variant run 'ab12...' failed at 'apply_review' (RuntimeError); see the server log`. The traceback
is in the server log, on the logger `nudgeiq.graph`, which also writes one line per attempt:
`node=draft_variants run=ab12... attempt=2 status=ok ms=388.1`. A run that fails while applying a
review ends as `"status": "error"` and its variants stay pending; use the ordinary approve and
reject endpoints on them. Traces live in memory with the run. Tests: `tests/test_graph_trace.py`.

### Reading a decision's trace

With `NUDGEIQ_ENGINE=graph`, `GET /decisions/{decision_id}/trace` returns the route the decision took
through the graph, one entry per node, in the same shape as a variant run's trace:

    {"decision_id": "d_9f3c1a", "engine": "graph", "entries": [
      {"seq": 1, "node": "load_state", "attempt": 1, "status": "ok", "duration_ms": 1.8,
       "wrote": ["bucket", "decision_id", "journey", "state", "steps"], "notes": [], ...},
      {"seq": 2, "node": "entry_guardrail", ...}, ... {"seq": 8, "node": "finalize", ...}]}

- The route is the story: `load_state, finalize` means the journey was closed; a path through
  `no_candidates` means nothing legal was left; all eight nodes means a message was sent.
- `notes` are the same lines the Live page shows (`Decision.steps`), grouped by the node that wrote them.
- It is **not** part of the Decision. `GET /decisions/{id}` and `POST /decide` are unchanged.
- `entries` is empty with the `classic` engine, after a restart, or for a decision older than the newest
  2000 (it is held in memory). The endpoint is a 404 only when the decision itself does not exist.
- No node is retried here (a send must not repeat). If a node fails, the error is raised as before and
  the failed attempt is logged on `nudgeiq.graph`: `node=dispatch run=r_ab12 attempt=1 status=error ...`.
  When a decision succeeds, a line ties the run to its id: `run=r_ab12 is decision d_9f3c1a`.

Tests: `tests/test_decision_trace.py`.

## Logs, errors and request ids

- Every response carries an `X-Request-ID` header. Send your own (letters, digits, `.`, `_`, `-`) and it
  is reused; otherwise one is made. Quote it when reporting a problem, then search the logs for it.
- One log line per request: method, path, status, time, request id (health checks only at `DEBUG`).
- An unexpected error returns `500 {"detail": "internal server error", "request_id": "..."}`; the
  traceback goes to the log, never to the client.
- A lost database connection returns `503 {"detail": "database unavailable", ...}`.

## Smoke check

With the server running:

    cd backend
    python -m app.smoke                  # read-only: health, campaigns, decisions, uplift
    python -m app.smoke --write          # also seeds 5 demo customers and runs one decision

It prints PASS or FAIL per check and exits with 1 if any failed. `--write` adds fake data to **your
Supabase database**, so do not use it once you have real customers.

## Tests and checks (backend)

    cd backend
    pytest                 # the PostgreSQL tests are skipped unless NUDGEIQ_TEST_DSN is set
    ruff check .
    mypy app

`app.config.settings` needs `NUDGEIQ_DATABASE_URL` to exist when the code is imported, so set it
(or have `backend/.env` exported) before running `pytest`.

**Never point `NUDGEIQ_TEST_DSN` at your real Supabase project.** The tests wipe every table before
each test. Create a second, empty Supabase project just for tests and use its Session pooler URL.

Frontend:

    cd frontend
    npm run typecheck
    npm run build          # type check, then a production build into frontend/dist

`npm run build` makes static files only. The `/api` proxy exists in the dev server alone, so a
deployed frontend needs a reverse proxy (or host rewrite) in front of the backend with this rule:
`/api/v1/*` goes to the backend **unchanged**, and every other `/api/*` goes to the backend with the
`/api` prefix removed (`/api/campaigns` becomes `/campaigns`). That is what `vite.config.ts` does.
The (commented-out) `frontend/nginx.conf` strips `/api` from everything, which would break the Admin
page's `/api/v1/...` calls, so do not copy it as it is.

The frontend only ever talks to the backend. It has no Supabase keys and needs none.

## Simulator and demos (no server needed)

    python -m app.simulator.run --customers 30000 --seed 1       # bandit vs random vs oracle
    python -m app.simulator.pipeline_demo                        # 6 sample customers through the agents
    python -m app.simulator.loop_demo                            # one full decide/outcome loop
    python -m app.simulator.full_run --customers 6000 --seed 1   # learner through real guardrails

All numbers come from fake data and placeholder config. They are not real business results.

## Background worker (Celery + Redis, optional)

You do **not** need this to use NudgeIQ. With the defaults (`NUDGEIQ_SCHEDULED_SENDS=0`,
`NUDGEIQ_ASYNC_OUTCOMES=0`) the API does everything itself and Redis is never touched. Turn the worker
on only if you want nudges delivered at their scheduled time, or outcomes processed in the background.

**8d-1** is the plumbing: a Redis queue, a Celery worker and a test task (`nudgeiq.ping`).
**8d-2** uses it for scheduled sends. **8d-3b** adds a `nudgeiq.process_outcome` task that rewards and learns
from one stored outcome (turned on with `NUDGEIQ_ASYNC_OUTCOMES=1`). See `backend/README.md`,
"Outcome processing".

### How scheduled sends work

With `NUDGEIQ_SCHEDULED_SENDS=1` (off by default; see below), a decision that sends a nudge does not
"send" it. It writes a row to the `scheduled_sends` table with the message and its send time.
`celery beat` wakes up every 30 seconds and asks the worker to deliver the rows that are due.

    API  --writes row-->  PostgreSQL  <--claims due rows--  worker  <--wake-up every 30 s--  beat (via Redis)

- **The schedule is in the database, not in Redis.** If Redis or the worker is down, the API keeps
  deciding and the rows wait; when they come back, due rows go out. (Checked live: Redis stopped,
  9 new decisions made, Redis restarted, all 9 delivered once.)
- **Never sent twice.** A worker takes a row by moving it from `scheduled` to `sending` in one
  database step, so two workers (or a repeated task) cannot both get it.
- **At most once.** If a worker dies after taking a row, that row becomes `failed` after 10 minutes
  and is **not** retried, because the message may already have gone out. Look at
  `GET /scheduled-sends?status=failed`.
- **Checked again at send time.** A send is skipped (status `skipped`, with a reason) if the customer
  unsubscribed or became uncontactable, lost the opt-in for that channel, or the journey already
  converted or exited. It is also skipped if it is found more than `NUDGEIQ_SEND_MAX_LATE_MINUTES`
  (default 120) after its time, so a worker that was down all night does not text people at 3 a.m.
- **Delivery today is a log line** (`SEND decision=... channel=...` in the worker log). A real SMS,
  push or email provider replaces the one function `log_deliver` in `app/worker/sends.py`.
- **Only with PostgreSQL.** With the switch on and no `NUDGEIQ_DATABASE_URL`, the API stops at
  start-up with a clear message. With the switch off, nothing changes from before.

Statuses: `scheduled` -> `sending` -> `sent` or `failed`; or `scheduled` -> `skipped`.
Read them with `GET /scheduled-sends` (optional `status` and `limit`) and
`GET /scheduled-sends/{decision_id}`.

Why not Celery's built-in delayed tasks? They hold a worker slot until the time comes (a T+3d send
would block everything behind it) and Redis re-delivers them after one hour. A table plus a
periodic check has neither problem.

### Running the worker

The worker and `beat` use the **same Supabase database** as the API, plus a Redis. Without Docker, get a
Redis from one of these: a free hosted one (for example Upstash, which gives you a `rediss://` URL),
Redis installed on your machine, or WSL on Windows. Then, in each terminal, set the same variables
(or load the same `.env`):

    cd backend
    export NUDGEIQ_DATABASE_URL=postgresql://postgres.<project-id>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres?sslmode=require
    export NUDGEIQ_REDIS_URL=redis://localhost:6379/0     # or your rediss:// URL
    export NUDGEIQ_SCHEDULED_SENDS=1
    uvicorn app.api.main:app                                     # terminal 1
    celery -A app.worker.celery_app worker --loglevel=INFO       # terminal 2
    celery -A app.worker.celery_app beat --loglevel=INFO         # terminal 3 (exactly one)
    python -m app.worker.check                                   # PASS or FAIL

Each process opens its own connection to Supabase, so on the free plan keep the worker concurrency
low (`--concurrency=2`). On Windows, add `--pool=solo` to the `worker` command.

To watch a send go out quickly, use `NUDGEIQ_DISPATCH_INTERVAL_SECONDS=5` and `/decide` with an
`as_of` in the past plus `NUDGEIQ_SEND_MAX_LATE_MINUTES=100000` (otherwise a send due days ago is
skipped as too late, which is the correct behaviour).

`check` fails in about a second with a plain message if Redis is down, and after `--timeout`
seconds (default 10) if Redis is up but no worker answers.

Tasks are acknowledged **after** they finish, so a worker that dies mid-task does not lose it,
which also means a task can run twice; the send guard above makes that safe. Messages are JSON
only (no pickle). Task results expire after one hour.

## Troubleshooting

- **"Backend not reachable"**: uvicorn is not running, or `VITE_API_TARGET` is wrong.
- **Backend stops at start-up with "database_url Field required"**: `NUDGEIQ_DATABASE_URL` is not set.
  Start uvicorn from the `backend` folder with `--env-file .env`, or export the variable.
- **`connection ... failed`, timeout, or "Network is unreachable"**: use the Session pooler string
  (port 5432), not the direct `db.<ref>.supabase.co` host; check the password (URL-encode special
  characters); and check the project is not paused.
- **`prepared statement ... does not exist`**: you used the Transaction pooler (port 6543). Switch to
  the Session pooler on port 5432.
- **Connection drops after the backend has been idle**: the API answers `503 "database unavailable"`.
  Restart uvicorn. The `keepalives` options in the example URL make this rarer.
- **`ModuleNotFoundError: No module named 'psycopg2'` at start-up**: the Admin endpoints
  (`/api/v1/...`) and Alembic use SQLAlchemy, which defaults to psycopg2 for a `postgresql://` address,
  and `requirements.txt` only lists psycopg 3. Either `pip install psycopg2-binary`, or make the
  SQLAlchemy URL `postgresql+psycopg://...`.
- **503 "no campaign is active"**: every campaign is archived or a draft. Activate one with
  `POST /campaigns/{id}/activate` (use `{"replace_active": true}` to swap).
- **`/decide` answers "wait: outside allowed hours"**: guardrails only allow 09:00-21:00 UTC. Pass
  `"as_of": "2026-11-02T10:00:00Z"` to pretend it is Monday morning.
- **Many customers are never nudged**: about 10% are holdout (control) by design.
- **Server will not start, mentions `NUDGEIQ_LLM`**: see the model settings above.
- **Generate variants returns 502**: model call failed (bad key 401, rate limit 429, timeout). Nothing was
  stored; try again. Use `NUDGEIQ_LLM=mock` to work offline.
- **Emails are not sent**: you need `NUDGEIQ_SEND_INLINE=1` (or the worker) plus `NUDGEIQ_SMTP_USER` and
  `NUDGEIQ_SMTP_PASSWORD`. For Gmail, use an App Password.
- **`check` says "could not reach Redis"**: Redis is not running, or `NUDGEIQ_REDIS_URL` points at the
  wrong host.
- **Nudges stay `scheduled` and never go out**: no `beat` is running (it is what wakes the worker),
  or the worker has no `NUDGEIQ_DATABASE_URL`. A send whose time was days ago is `skipped` as too
  late; that is intended.
- **API stops with "NUDGEIQ_SCHEDULED_SENDS is on"**: scheduled sends need a Redis and the worker. Start
  them or set `NUDGEIQ_SCHEDULED_SENDS=0`.
- **`check` says "no answer ... is a worker running?"**: Redis is fine but no worker is listening on
  the `nudgeiq` queue. Start one.
- **Port 8000 or 5173 busy**: `uvicorn app.api.main:app --port 8001` plus `VITE_API_TARGET=http://127.0.0.1:8001`.

## Where to read more

- `backend/README.md`: models, agents, every endpoint, analytics and variant rules in detail. Some of it
  still describes the old memory, JSON-file and Docker modes.
- `frontend/README.md`: how the UI talks to the API.
- `frontend/API-CONTRACT-*.md`: endpoints the UI needs.
- `docs/langgraph-design.md`: the decision graph and the variant graph.
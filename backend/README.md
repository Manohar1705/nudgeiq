# NudgeIQ backend

FastAPI service that decides which nudge (channel, timing, offer, message) to send each customer,
applies hard guardrails, learns from outcomes, and measures uplift against a holdout group.
Storage is **Supabase** (hosted PostgreSQL). There is no Docker setup and no in-memory or
JSON-file mode: the service will not start without `NUDGEIQ_DATABASE_URL`.

The project-level `README.md` has the full setup, environment-variable table and troubleshooting.
This file is a short map of the backend.

## Run it

Needs Python 3.12 or newer and a Supabase project.

    python3 -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env                                  # Windows: copy .env.example .env
    # edit .env: set NUDGEIQ_DATABASE_URL to your Supabase Session pooler URL (port 5432)
    uvicorn app.api.main:app --reload --env-file .env

- Health check: http://127.0.0.1:8000/health
- Every endpoint, with a try-it form: http://127.0.0.1:8000/docs
- Run **one** uvicorn process only (the repository shares one database connection).

Tables are created automatically on first connect (`app/repository/schema.sql`, safe to repeat), and
the first start also creates the live `target_cart` campaign. To do that without starting the server:

    python -m app.repository.init_db --seed

Use the **Session pooler** (port 5432), not the Transaction pooler (6543). URL-encode special
characters in the password. Never commit `.env`.

## Layout

    app/
    ├── api/            FastAPI app (main.py), campaign and variant-run routers, demo, hardening
    │   └── endpoints/  Admin CRUD at /api/v1: brands, customers, products, promotions
    ├── agents/         eligibility, channel, timing, offer, message, guardrail, reward, state
    ├── graph/          LangGraph versions of the decision and variant flows, plus traces
    ├── orchestrator/   decisions, outcomes, analytics, insights, dispatch of sends
    ├── campaigns/      campaign validation, service and variant generator
    ├── llm/            model clients: mock, Groq, Gemini, OpenRouter, fallback chain
    ├── repository/     PostgresRepository, schema.sql, init_db
    ├── database/       SQLAlchemy connection used by the /api/v1 Admin endpoints
    ├── worker/         Celery app and tasks (optional)
    ├── simulator/      offline simulator and demos
    └── smoke.py        end-to-end check against a running server
    tests/              pytest suite

## Main endpoints

| Area | Endpoints |
|---|---|
| Health | `GET /health` |
| Customers | `POST /customers`, `GET /customers`, `GET /customers/{id}` |
| Decisions | `POST /events`, `POST /decide`, `GET /decisions`, `GET /decisions/{id}`, `GET /decisions/{id}/trace` |
| Outcomes | `POST /outcomes` (answers 202 when async outcomes are on) |
| Scheduled sends | `GET /scheduled-sends`, `GET /scheduled-sends/{decision_id}` |
| Insights | `GET /insights/uplift`, `/insights/uplift/by/{dimension}`, `/insights/messages`, `/insights/guardrails` |
| Campaigns | `GET/POST /campaigns`, `GET/PUT /campaigns/{id}`, `clone`, `activate`, `archive`, `validate`, `validation` |
| Templates and variants | `/campaigns/{id}/templates`, `/campaigns/{id}/variants` (`generate`, `approve`, `reject`) |
| Variant runs (LangGraph) | `POST /campaigns/{id}/variant-runs`, `GET .../{run_id}`, `POST .../{run_id}/review` |
| Demo | `POST /demo/respond` (simulate a customer reaction) |
| Admin | `/api/v1/...` for brands, customers, products and promotions |

`POST /demo/seed` exists in the code but is commented out. Add customers through the Admin page or
`POST /customers`.

## How it works

- **Decision:** eligibility, then channel, timing, offer and message agents propose an action; the
  guardrail agent can block or change it. Guardrails are hard rules the learned policy cannot override.
  About 10% of customers are a holdout (control) and are deliberately not nudged.
- **Learning:** each outcome is turned into a reward and updates the policy. Uplift is measured
  against the holdout group.
- **Engines:** `NUDGEIQ_ENGINE=classic` (plain Python) or `graph` (LangGraph). Same decisions.
- **Messages:** variants are written by a model (or the mock) and stay `pending` until a person
  approves them. Nothing is sent before approval.
- **Sending:** with `NUDGEIQ_SEND_INLINE=1` plus SMTP settings, email goes out for real; SMS and
  push are only logged.

## Models (LLM)

`NUDGEIQ_LLM` is `mock` (default, offline), `groq`, `gemini`, `openrouter` or `chain`. Put the matching
free API key and model name in `.env`. A wrong setting stops start-up with a clear message; it never
falls back to the mock silently.

## Background worker (optional)

Off by default. Only needed for scheduled sends (`NUDGEIQ_SCHEDULED_SENDS=1`) or background outcomes
(`NUDGEIQ_ASYNC_OUTCOMES=1`). It needs Redis (`NUDGEIQ_REDIS_URL`) and the same Supabase URL:

    celery -A app.worker.celery_app worker --loglevel=INFO --concurrency=2
    celery -A app.worker.celery_app beat --loglevel=INFO       # exactly one
    python -m app.worker.check

On Windows add `--pool=solo` to the worker command.

## Tests and checks

    pytest            # PostgreSQL tests are skipped unless NUDGEIQ_TEST_DSN is set
    ruff check .
    mypy app
    python -m app.smoke            # read-only check of a running server
    python -m app.smoke --write    # also adds demo customers to your database

Set `NUDGEIQ_DATABASE_URL` before running `pytest` (the settings are read when the code is
imported). **Never point `NUDGEIQ_TEST_DSN` at your real Supabase project**: the tests wipe every
table. Use a second, empty Supabase project.

## Known issues

- `psycopg2` is not in `requirements.txt`, but the `/api/v1` Admin endpoints use SQLAlchemy with a
  `postgresql://` URL, which needs it. Install `psycopg2-binary` or use `postgresql+psycopg://`.
- `app/config.py` is leftover code (shadowed by the `app/config/` package) and can be deleted.
- Guardrail hours are checked in UTC; one campaign is live at a time; there is no login.
# Setup guide

1. Copy `.env.example` to `.env` (PowerShell: `Copy-Item .env.example .env`).
2. Replace `API_KEY` with a long random secret. Production requires at least 32 characters and rejects the development placeholder.
3. Run `docker compose up --build`.
4. Open the dashboard at http://localhost:5173 and API docs at http://localhost:8000/docs.
5. Enter the API key in the dashboard; it is held in component state and is not written to localStorage.

## Local setup

Backend: use Python 3.12, install `backend/requirements-dev.txt`, set `DATABASE_URL=sqlite:///./agentops.db` and `API_KEY`, then run `alembic upgrade head` and `uvicorn app.main:app --reload` from `backend`.

Frontend: use Node 22, then run `npm install`, `npm audit --audit-level=high` and `npm run dev` from `frontend`.

## Database migrations

Alembic migrations run automatically when the API starts and can also be run manually with `cd backend && alembic upgrade head`. The initial migration creates missing tables, adds unique trace/evaluation indexes, and cleans up duplicate historical evaluation rows by retaining the latest result. It refuses to start if historical trace records contain duplicate external trace IDs, because silently choosing one would make trace lookup ambiguous. Back up the database before applying migrations.

## Checks

`cd backend && alembic upgrade head && python -m compileall -q app tests && ruff check app tests --select F && pytest -q`

`cd frontend && npm install && npm audit --audit-level=high && npm run build`

The in-memory rate limiter is bounded but per-process. Put a shared gateway/Redis limiter in front of multi-worker or multi-instance deployments. The Compose database credentials are for local development only; use managed secrets and restricted network access for production.

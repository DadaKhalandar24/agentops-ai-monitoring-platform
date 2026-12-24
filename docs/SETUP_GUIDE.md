# Setup guide

1. Copy `.env.example` to `.env` and replace `API_KEY` with a long random secret.
2. Run `docker compose up --build`.
3. Open the dashboard at http://localhost:5173 and API docs at http://localhost:8000/docs.
4. Enter the API key in the dashboard. Send traces to `POST /api/v1/traces`.

Local backend: install `backend/requirements.txt`, set `DATABASE_URL=sqlite:///./agentops.db` and `API_KEY`, then run `uvicorn app.main:app --reload` from `backend`. Frontend: run `npm install && npm run dev` from `frontend`.

Checks: `cd backend && pytest -q && ruff check app tests`; `cd frontend && npm install && npm run build`. Use Python 3.12 and Node 22. The Compose database credentials are for local development only.

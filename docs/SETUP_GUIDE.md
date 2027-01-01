# Beginner setup guide

This guide covers a local development run and the Docker Compose run. The commands assume a terminal opened in the repository root.

## 1. Supported operating systems

- Windows 10/11 (PowerShell or Windows Terminal; Docker Desktop with WSL2 recommended)
- macOS (Docker Desktop)
- Linux (Docker Engine and the Docker Compose plugin)

## 2. Prerequisites

| Tool | Version | Purpose |
|---|---:|---|
| Git | 2.40+ | Clone the repository |
| Docker Desktop / Docker Engine | Current stable with Compose v2 | Run API, database and dashboard together |
| Python | 3.12.x | Backend local development |
| Node.js | 22.x | Frontend local development |
| npm | 10.x or compatible with Node 22 | Frontend dependencies |

You do not need an OpenAI or other model-provider API key. The current evaluator is deterministic and does not call an external model.

## 3. Clone the repository

```bash
git clone https://github.com/DadaKhalandar24/agentops-ai-monitoring-platform.git
cd agentops-ai-monitoring-platform
```

To test a pull request branch instead of the default branch:

```bash
git fetch origin pull/6/head:pr-6
git checkout pr-6
```

## 4. Configure environment variables

Create your local environment file:

- macOS/Linux: `cp .env.example .env`
- Windows PowerShell: `Copy-Item .env.example .env`

Edit `.env` and replace the API key with a unique random secret. For example, generate one with Python:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Do not commit `.env` or share its value.

| Variable | Example/default | Description |
|---|---|---|
| `ENVIRONMENT` | `development` | Runtime mode. Set to `production` for production startup validation. |
| `DATABASE_URL` | Compose PostgreSQL URL | SQLAlchemy database connection. Compose overrides this to reach its database service. For local SQLite use `sqlite:///./agentops.db`. |
| `API_KEY` | Replace placeholder | Shared API credential sent as `X-API-Key`. Production requires a unique value of at least 32 characters. |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed to call the API. Do not use wildcard origins in production. |
| `MAX_REQUEST_BYTES` | `1000000` | Maximum accepted request-body size in bytes. |
| `RATE_LIMIT_PER_MINUTE` | `120` | Per-process request limit per client per minute. Not shared across replicas. |
| `JUDGE_BASE_URL` | Empty (disabled) | Optional OpenAI-compatible judge API base URL. |
| `JUDGE_API_KEY` | Empty (disabled) | API key for the configured judge provider. |
| `JUDGE_MODEL` | `gpt-4o-mini` | Model name sent to the judge provider. |
| `ALERT_WEBHOOK_URL` | Empty (disabled) | Optional HTTPS destination for alert JSON. |
| `ALERT_WEBHOOK_SECRET` | Empty (unsigned) | Optional HMAC-SHA256 signing secret for webhook verification. |
| `ALERT_LATENCY_MS` | Empty (disabled) | Optional alert threshold for trace latency in milliseconds. |
| `ALERT_COST_USD` | Empty (disabled) | Optional alert threshold for trace cost in USD. |
| `VITE_API_URL` | `http://localhost:8000/api/v1` | Dashboard API base URL. This is a frontend build/dev setting, not a secret. |

## 5. Run with Docker Compose (recommended)

```bash
docker compose up --build
```

Wait for the database health check and API startup. Open:

- Dashboard: http://localhost:5173
- API documentation: http://localhost:8000/docs
- Health endpoint: http://localhost:8000/api/v1/health

Enter the `API_KEY` value from `.env` in the dashboard and select Connect. To stop the stack, press Ctrl+C and run `docker compose down`. To also delete the local database volume, use `docker compose down -v` (this permanently deletes local data).

The Compose PostgreSQL username/password are development defaults. Change them and use managed secrets before any shared or production deployment.

## 6. Run locally without Docker

### Backend

```bash
cd backend
python -m venv .venv
```

Activate the environment:

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

Install and configure:

```bash
python -m pip install -r requirements-dev.txt
```

Set environment variables in the same terminal:

- PowerShell:
  ```powershell
  $env:API_KEY="your-local-secret"
  $env:DATABASE_URL="sqlite:///./agentops.db"
  ```
- macOS/Linux:
  ```bash
  export API_KEY="your-local-secret"
  export DATABASE_URL="sqlite:///./agentops.db"
  ```

Start the API (migrations are applied by the application startup):

```bash
uvicorn app.main:app --reload
```

### Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and enter the backend API key.

## 7. Verify the installation

Check the health endpoint in a browser or terminal:

```bash
curl http://localhost:8000/api/v1/health
```

Expected response contains `"status":"ok"`.

Send a sample normalized trace (replace the API key):

```bash
curl -X POST http://localhost:8000/api/v1/traces \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-local-secret" \
  -d '{"trace_id":"demo-001","agent_name":"demo-agent","status":"completed","output_data":{"answer":"hello"},"duration_ms":125,"tokens_in":10,"tokens_out":15,"cost_usd":0.001}'
```

Then open the dashboard and connect with the same key. The record should appear under Recent executions. To evaluate it:

```bash
curl -X POST http://localhost:8000/api/v1/traces/demo-001/evaluate \
  -H "X-API-Key: your-local-secret"
```

For OTLP/HTTP JSON, send an OpenTelemetry `ExportTraceServiceRequest` to `http://localhost:8000/v1/traces` with `Content-Type: application/json` and the same `X-API-Key` header. See [OTLP ingestion](OTLP_INGESTION.md).

## 8. Run tests and quality checks

Backend (from `backend`):

```bash
python -m pip install -r requirements-dev.txt
alembic upgrade head
python -m pip check
pip-audit -r requirements-dev.txt
python -m compileall -q app tests migrations
ruff check app tests migrations --select F
pytest -q
```

Frontend (from `frontend`):

```bash
npm install
npm audit --audit-level=high
npm run build
```

GitHub Actions runs these backend and frontend checks on pushes and pull requests to `main`.

## 9. Troubleshooting

- **Port 8000 or 5173 is already in use:** stop the process using that port or change the published port in `docker-compose.yml`.
- **Dashboard reports HTTP 401:** ensure the key entered in the dashboard exactly matches `API_KEY` in the API container/environment.
- **Dashboard cannot reach the API:** check that the API container is healthy, that port 8000 is published, and that `VITE_API_URL` points to the browser-reachable API URL (not the internal Compose service name).
- **Production startup rejects the key:** set `ENVIRONMENT=production` and use a unique API key with at least 32 characters; do not use a documented placeholder.
- **Database connection fails:** wait for PostgreSQL health checks; verify the database URL and container logs with `docker compose logs api db`.
- **Migration fails:** back up the database before retrying. See the migration notes in [API.md](API.md) and inspect `docker compose logs api`.
- **npm audit reports a vulnerability:** review the advisory and update compatible dependencies; do not bypass a high-severity audit failure without assessing the impact.
- **OTLP export rejected:** ensure the body is OTLP/HTTP JSON (not protobuf binary), the request is below `MAX_REQUEST_BYTES`, and the IDs are valid OTLP Base64 or supported legacy hexadecimal values.
- **Rate limit returns HTTP 429:** wait for the `Retry-After` interval. The current limiter is per process and resets when the process restarts.

# GenAI Stack

A document chat application built with Next.js, FastAPI, PostgreSQL, pgvector, Celery, and Gemini. Upload PDF, DOCX, or TXT files, select documents for a chat, and ask questions with source references.

## Features

- Owner-scoped document libraries and conversations.
- Background document extraction and indexing with Celery and Redis.
- PostgreSQL storage for chat history and document metadata, with pgvector for embeddings and retrieval.
- Streaming Markdown answers with source references.
- Local file storage for development and presigned S3 uploads for deployment.
- Backend service tests and a small retrieval evaluation example.

## Architecture

```text
Browser ── Next.js frontend ── server-side /api proxy ── FastAPI
                                            ├── PostgreSQL + pgvector
                                            ├── local upload volume or private S3 bucket
                                            └── Gemini chat + embeddings
FastAPI ── publishes document IDs ── Redis broker ── Celery workers
Celery Beat ── schedules recovery and abandoned-upload cleanup
```

Next.js keeps the backend access token in an encrypted HttpOnly cookie and forwards authenticated requests through its server-side `/api` route. FastAPI owns revocable refresh sessions and scopes documents, chats, and retrieval to the signed-in user. Alembic manages the PostgreSQL schema.

The API queues indexing after saving a document record. Celery workers extract text, generate embeddings, and update the document state in PostgreSQL. Chat retrieves relevant chunks and streams Gemini's answer to the frontend, which renders Markdown and source references.

The local setup stores uploads in a Docker volume shared with the worker. With S3 storage, the browser uploads through a presigned POST. The worker verifies the file before indexing it; Celery Beat schedules recovery and temporary-upload cleanup.

The API and worker use the AWS SDK credential chain when S3 storage is enabled. Keep the bucket private and grant only the object permissions the workloads need.

## Local setup with Docker

1. Copy `.env.example` to `.env` at the repository root. Set a long random `SECRET_KEY`, a private `LOCAL_POSTGRES_PASSWORD`, and a `GEMINI_API_KEY` from a project eligible for the Gemini API. Keep `.env` out of Git. Leave `STORAGE_BACKEND=local` for Docker Compose.
2. Start Docker, then run `docker compose up --build` from the repository root.
3. Open `http://localhost:3000`. Next.js forwards `/api/*` to FastAPI. The API also listens directly at `http://localhost:8000`, with API docs at `/docs`.

The frontend can run without a model key, but document indexing and answers require one. Docker Compose starts PostgreSQL with pgvector, Redis, the API, frontend, Celery worker, and one Beat scheduler.

## Deployment

The frontend and backend have [separate GitHub Actions workflows](.github/workflows). Pull requests run checks. During an active EKS session, deployment builds separate ECR images and updates the Next.js, FastAPI, Celery, and Redis workloads. GitHub Actions assumes an AWS role through OIDC; application secrets come from SSM Parameter Store.

See the [AWS session runbook](docs/aws-session-runbook.md) for infrastructure setup, session status, data retention, and teardown.

## Run each app separately

Backend, with PostgreSQL/pgvector and Redis already available:

```bash
cd backend
python3.11 -m venv venv
venv/bin/pip install -r requirements-dev.txt
cp .env.example .env  # set DATABASE_URL, CELERY_BROKER_URL, SECRET_KEY, and GEMINI_API_KEY
venv/bin/alembic upgrade head
venv/bin/uvicorn app.main:app --reload
# in another terminal: venv/bin/celery -A app.workers.celery_app:celery_app worker --loglevel=info
# in a third terminal: venv/bin/celery -A app.workers.celery_app:celery_app beat --loglevel=info
```

Frontend:

```bash
cd frontend
npm ci
cp .env.example .env.local
npm run dev
```

`BACKEND_API_URL` is read by the Next.js server at runtime. For local development, it defaults to `http://localhost:8000`; in Kubernetes it points to the internal backend Service. Set a separate random `BFF_SESSION_KEY` with at least 32 characters for Next.js cookie encryption; changing it invalidates existing access cookies, which can be renewed with the refresh cookie. Browser API requests use the same `/api` origin as the page. Set `COOKIE_SECURE=true` behind HTTPS. The browser never receives the backend URL, model key, or raw backend access token.

## Evaluation and checks

```bash
cd backend
venv/bin/python -m pytest -q
venv/bin/python -m app.modules.evaluation.run --dataset evals/support_cases.json --email you@example.com
cd ../frontend
npm run lint
npm test
npm run build
```

Create the evaluation user first. The evaluation command indexes its fixture under that user, calls the configured embedding model, and reports Recall@k and MRR with per-case ranks. The bundled two-case fixture is a smoke example, **not a resume benchmark**. Add a larger, reviewed, held-out dataset and measure answer correctness, citation support, latency, and cost before claiming improvements.

## Project layout

- `backend/app/modules/auth`: users, revocable sessions, protected routes
- `backend/app/modules/documents`: upload metadata, owner-scoped lifecycle, text extraction
- `backend/app/modules/ingestion`: indexing, Celery dispatch, and recovery logic
- `backend/app/workers`: Celery app, index task, and periodic maintenance tasks
- `backend/app/modules/retrieval`: pgvector search and owner/document filters
- `backend/app/modules/chat`: chats, selected documents, messages, grounded answers
- `backend/app/modules/evaluation`: retrieval metrics and runner
- `backend/app/integrations/storage.py`: local and private S3 document storage
- `backend/alembic`: database migrations; `alembic_version` tracks the applied revision
- `frontend/src/features`: authentication and document chat UI
- `frontend/src/app`: Next.js pages and the streaming API proxy route
- `frontend/src/lib`: API client, optional Sentry and OpenTelemetry setup
- `docs/rag-product-plan.md`: active phases and remaining production work

Optional `SENTRY_DSN` and `OTEL_EXPORTER_OTLP_ENDPOINT` enable API error reporting and OTLP traces. The frontend has corresponding `NEXT_PUBLIC_` variables; its OTLP collector must allow browser CORS. Request bodies, document contents, and model prompts are excluded from application logs.

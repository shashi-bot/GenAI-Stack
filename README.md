# GenAI Stack

An evidence-first document chat application. Upload PDF, DOCX, or TXT files into a private library, select documents for a chat, and ask questions with source references. The frontend and API live in one repository and build independently.

## Architecture

```text
Browser ── Next.js frontend ── server-side /api proxy ── FastAPI
                                            ├── PostgreSQL + pgvector
                                            ├── local upload volume or private S3 bucket
                                            └── Gemini chat + embeddings
FastAPI ── publishes document IDs ── Redis broker ── Celery workers
Celery Beat ── schedules recovery and abandoned-upload cleanup
```

The API uses a short-lived access token and a revocable refresh session. Next.js encrypts the access token into an HttpOnly cookie that browser JavaScript cannot read; its server-side `/api` route decrypts the token and attaches the bearer header when calling FastAPI. The backend refresh cookie is also HttpOnly and rotates on refresh. Each document, chat, and retrieval query is scoped to its owner. Alembic creates the schema, including pgvector, when the API container starts. The API publishes Celery tasks to Redis after the document record commits. Celery workers process them separately from API replicas and record `pending`, `processing`, `ready`, or `failed` status in PostgreSQL. Celery Beat runs one scheduler for missed-job recovery and abandoned S3 upload cleanup. Redis carries task messages; PostgreSQL remains the source of truth for document state. No Celery result backend is needed.

Chat uses an authenticated POST stream of newline-delimited JSON events. Text deltas appear as Gemini generates them; the final event contains the saved message with checked citations. The frontend renders assistant Markdown with `react-markdown` and scrolls inside a fixed-height chat panel.

The local setup stores uploads in a Docker volume shared with the worker. For hosts that do not share a volume, set `STORAGE_BACKEND=s3` and `S3_BUCKET` to an existing private bucket in `ap-south-1`. In S3 mode, the API returns a five-minute presigned POST; the browser uploads to a temporary key, then calls the completion endpoint. The API checks size and content type before queuing indexing. The worker downloads the object once, verifies its SHA-256, extracts text from the same temporary file, and promotes the verified object to a private final key. Celery Beat schedules abandoned-upload cleanup after one hour. An AWS S3 bucket, ECR repositories, and EKS cluster have been created; RDS is creating and public routing remains pending.

The API and worker use the AWS SDK credential chain. The `GenAiStackPodS3` role grants `s3:PutObject`, `s3:GetObject`, and `s3:DeleteObject` on this bucket's objects. The bucket blocks public access and has a lifecycle rule for temporary `staging/` objects. The Pod Identity association is ready; browser CORS for the final public origin remains pending.

## AWS deployment status

The frontend and backend have [separate GitHub Actions workflows](.github/workflows). Pull requests run checks; merges to `main` deploy only while the temporary EKS session is active. Images go to separate ECR repositories, then Kubernetes runs the Next.js frontend, FastAPI API, Celery worker, Beat, and Redis. GitHub Actions assumes a scoped AWS role through OIDC; application secrets come from SSM Parameter Store. See the [AWS session runbook](docs/aws-session-runbook.md) for teardown and restart decisions.

The private S3 bucket, ECR repositories, OIDC provider, IAM roles, and three app parameters are created. **EKS, its worker node, RDS, the frontend, FastAPI backend, Celery worker, Celery Beat, and Redis are running.** The backend migration reached revision `2b1c3d4e5f60`, and the RDS `vector` extension is active. AWS lists both Elastic Load Balancing and CloudFront as available in the new Free plan, but this account received separate creation restrictions for each service. The frontend Service temporarily uses NodePort while account support reviews them; a load balancer remains the preferred public route if AWS enables it. The backend workflow builds its database URL from the RDS-managed secret during deployment, so no database password is committed to Git. For local access while the public route is blocked, run `kubectl -n genai-stack port-forward service/frontend 3000:80` and open `http://localhost:3000`. See the [AWS session runbook](docs/aws-session-runbook.md) for the blocker and teardown decisions.

## Local setup with Docker

1. Copy `.env.example` to `.env` at the repository root. Set a long random `SECRET_KEY`, a private `LOCAL_POSTGRES_PASSWORD`, and a `GEMINI_API_KEY` from a project eligible for the Gemini API. Keep `.env` out of Git. Leave `STORAGE_BACKEND=local` for Docker Compose.
2. Start Docker, then run `docker compose up --build` from the repository root.
3. Open `http://localhost:3000`. Next.js forwards `/api/*` to FastAPI. The API also listens directly at `http://localhost:8000`, with API docs at `/docs`.

The frontend can run without a model key, but document indexing will fail until one is configured. Retry a failed document after configuring the key. The Celery worker shares the upload volume and database with the API; Redis is only the task broker. Docker Compose persists Redis data with AOF. Run exactly one Beat instance per environment, and use a protected Redis URL with TLS outside local development.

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

# Document RAG product plan

Decision recorded: 2026-12-24. Keep `frontend/` and `backend/` in this repository with separate builds and deployments. The repository's Git history retains the old builder; the application is now a document library and source-grounded chat product.

Publication decision: overhaul the existing GitHub `GenAI-Stack` repository. The sanitized final tree is under review in the `deploy/aws-session` branch; the old workflow builder remains available in Git history. The resume should identify the finished project as “GenAI-Stack — Evidence-first Document RAG.” Review tracked files and Git history for secrets before publishing.

## Why this scope

The current resume already demonstrates workflow orchestration in the Toflow role. The project should demonstrate complementary AI engineering depth: ingestion, retrieval, evaluation, grounded generation, reliability, observability, and cost control. Do not put a score on the resume until a repeatable evaluation produces it.

## Product behavior

1. A signed-in user uploads PDF, DOCX, or TXT files to a private document library. The API stores metadata and an owner ID. Local development uses a shared volume. Hosted S3 mode uses an authenticated initiation request, a presigned browser upload, and a verified completion request before indexing. Upload is independent of chat.
2. A Celery worker takes an index task from Redis, extracts text, records a chunking version, creates embeddings once, and writes chunks/vectors to PostgreSQL with pgvector. One Celery Beat process schedules recovery of missed tasks and cleanup of abandoned S3 uploads. The UI shows queued, processing, ready, and failed states with a retry action. Document versioning remains planned.
3. A user creates a chat, chooses one or more documents, and can change that selection later. A question only searches the chosen documents owned by that user. Reusable collections remain planned.
4. The API retrieves relevant chunks, builds a grounded prompt with source IDs, and returns an answer with verified source IDs. It abstains when no chunks or no valid source IDs are available. Model token counts are stored when the provider supplies them. Reranking, confidence calibration, cost accounting, and feedback remain planned.
5. A developer evaluation set will contain answerable, unanswerable, multi-document, and tenant-isolation cases. The current two-case fixture is only a retrieval smoke example; a reviewed benchmark and answer-quality rubric remain to be built.

## Target modules

```text
backend/app/modules/
  auth/          # account, revocable sessions, ownership
  documents/     # upload metadata and lifecycle
  ingestion/     # extraction, chunking, indexing jobs
  retrieval/     # vector/hybrid search, filters, optional reranking
  chat/          # chats, messages, grounded answer orchestration
  evaluation/    # datasets, runs, metrics and reports
backend/app/integrations/
  gemini.py      # server-owned model and embedding access
  storage.py     # local and private S3 storage adapter
frontend/src/
  app/           # Next.js pages, providers, and runtime /api proxy
  features/auth/ # auth provider and sign-in
  features/workspace/ # document library and chat screen
  lib/           # API client and optional telemetry
```

## Phases and exit checks

| Phase | State | Exit check |
| --- | --- | --- |
| 1. Backend foundation | Complete locally | Initial Alembic migration applied to disposable PostgreSQL/pgvector; clean dependency install and Argon2 auth/session tests pass |
| 2. Replace builder domain | Complete in code | No workflow tables/routes/UI; chats select owned documents; old builder code removed |
| 3. Durable ingestion | In progress | Local/S3 adapters, signed S3 upload, worker-side checksum verification and final-key promotion, on-demand owner-scoped downloads, Celery/Redis queue, Beat recovery and cleanup implemented. A live S3 upload through local port-forward produced a ready document with 73 indexed chunks; public HTTPS browser flow and document versioning remain to be checked |
| 4. Retrieval and grounded answers | In progress | Owner/document filters and source IDs tested; one live Gemini-backed pgvector answer returned the expected fact with a citation on 2026-12-25. Retrieval quality and abstention calibration pending |
| 5. Evaluation | In progress | Recall@k/MRR runner and two-case fixture exist; reviewed benchmark and answer-quality evaluation pending |
| 6. Performance and operations | In progress | Structured logs, optional Sentry/OTLP, and unprivileged Celery containers wired; usage/cost, rate limits and load results pending |
| 7. Frontend and deployment | In progress | Next.js App Router serves the document/chat UI and proxies same-origin `/api` traffic to FastAPI. The browser gets an encrypted HttpOnly access cookie; Next.js supplies the backend bearer token, while the backend rotates its refresh cookie. Build, lint, cookie/stream/auth proxy tests pass. Frontend and backend run on EKS behind a verified CloudFront HTTPS route. Full browser sign-in, upload, and chat through CloudFront remain to be checked |
| 8. Resume evidence | Planned | Measured baseline and improvement report with dataset size, method, tradeoffs, and reproducible commands |

## Measurement rules

- Retrieval Recall@k asks whether the labeled supporting chunk appears in the top k; MRR describes its rank. Measure with a held-out set and report k and sample size.
- Answer correctness and faithfulness are separate: a plausible answer may lack support. Use reviewed reference answers and citations, not a single vague “accuracy” number.
- Report latency p50 and p95, model usage cost, error rate, and ingestion time using the same test configuration when comparing changes.
- Never invent resume metrics. Record dataset version, model, chunk size, embedding model, search mode, and run date alongside every result.

## AWS deployment learning track (2026-12-25)

The [AWS session runbook](aws-session-runbook.md) is the source of truth for the temporary deployment, teardown, data retention, and restart sequence. EKS, RDS, application pods, the frontend Network Load Balancer, and CloudFront distribution `E2JI0M8QO73L5G` are running. The HTTPS homepage and health endpoint respond at `https://d1ccrwlk6qvafj.cloudfront.net`.

The selected AWS Region is `ap-south-1`. The project was checked through `GetAccountPlanState` and was `FREE`/`ACTIVE` with USD 137.56 remaining credits on 2026-12-30; the balance changes with usage. Recheck the plan immediately before and after any cloud mutation. The user chose **temporary EKS sessions**, normally running for 2–3 days and then fully torn down until the next session. Scale-to-zero worker nodes alone does not stop the EKS control-plane charge; delete the cluster and its associated load balancer to stop those hourly charges. Service availability on the Free plan does not imply zero usage cost.

| Step | AWS/DevOps concept | Intended result | Status |
| --- | --- | --- | --- |
| 1. Inventory and cost boundary | Free plan status, credits, selected Region, existing resources | Avoid a paid-plan transition and choose a sustainable footprint | Complete: plan checked before and after AWS changes; one worker EC2 instance is running |
| 2. Runtime design | EKS, pods, deployments, services, ingress, teardown | API, Celery worker, and Beat run as separate Kubernetes workloads; frontend remains a separate build/deployment | EKS cluster, single worker, frontend, backend, Celery worker, Beat, and Redis are active behind the CloudFront HTTPS endpoint |
| 3. Identity and network | Pod identity, security groups, load balancer, CloudFront | Workloads get short-lived AWS credentials and the browser uses an AWS-provided HTTPS URL | GitHub OIDC, namespace-scoped deployment access, Pod Identity, private DB network, healthy frontend load balancer, and CloudFront route verified |
| 4. Durable uploads | Private S3 bucket, CORS, presigned POST, lifecycle | Browser uploads directly; API and worker access via scoped pod permissions | Private bucket, scoped pod role, CORS for local and CloudFront origins, and live S3 indexing verified; public browser upload still pending |
| 5. Database and data retention | RDS PostgreSQL/pgvector, snapshots, restore, Redis | Restore RDS from a retained snapshot for each session; delete the DB instance after a verified final snapshot; treat Redis as disposable | Single-AZ RDS PostgreSQL 18.7 available; Alembic revision and pgvector extension verified; snapshot restore still untested |
| 6. Separate frontend | Next.js server, HTTPS, browser origin | Frontend deploys separately; server proxies same-origin `/api` to the private backend Service | Frontend deployed on EKS; CloudFront homepage and health returned 200 over HTTPS |
| 7. CI/CD | GitHub Actions on merge to `main`, scoped AWS access, migrations, rollout, smoke check | Test, build, deploy, and verify both parts from one merge | Separate frontend/backend workflows and GitHub OIDC role deployed; backend redeploy passed with the HTTPS `PUBLIC_ORIGIN` |
| 8. Operations | CloudWatch, Sentry, OpenTelemetry, budgets/credit checks | Logs, traces, alerting, and a teardown procedure | Planned |

The temporary EKS design is a learning deployment, **not** a 1,000-concurrent-user or high-availability claim. Measure load before claiming capacity. Keeping RDS running, even stopped beyond seven days, does not fit the teardown goal; a stopped RDS instance restarts automatically after seven days. A retained snapshot and retained private S3 objects continue to use storage and can incur costs. Never destroy the only database copy before verifying the final snapshot. S3 upload objects remain in the same bucket across sessions; only temporary `staging/` objects should expire automatically. If the DB snapshot is lost but S3 remains, uploaded files are not automatically restored as document records and vectors.

Interview framing: start with requirements and cost constraints, draw the request and upload paths, explain the trust boundary (browser ↔ API ↔ private S3/DB), then explain deployment, observability, backup/restore, failure modes, and what would change at higher traffic. Each cloud step should have a reason, a verification command/check, and a rollback or recovery action.

## Immediate changes

- Verify the signed S3 upload and on-demand download URL through the CloudFront HTTPS origin. The browser uploads once to a temporary object key; the worker downloads that object once, checks SHA-256, extracts text from the same temporary file, and promotes the verified object to its final key. Least-privilege workload permissions and staging-object lifecycle cleanup are in place; S3 CORS now includes the CloudFront origin.
- The local upload → worker → pgvector → chat path succeeded with a synthetic document and server-held Gemini key on 2026-12-25. The document became `ready`, the answer included the expected fact, and one source citation was returned. This is a functional smoke check, not a quality benchmark. Alembic and the vector extension were also verified locally.
- Benchmark ingestion throughput, p95 queue wait, and failure recovery before claiming any user capacity on a resume. Unit tests use a fake broker; one live Celery/Redis upload/worker handoff was checked, which does not prove a 1,000-user load.
- Repeat the S3 upload and download flow through CloudFront in a signed-in browser. Add document versioning and a larger labeled benchmark before reporting any quality score.
- Keep the first database migration as a new baseline because the user confirmed no existing PostgreSQL database or Chroma data needs migration. Local Chroma data and local uploads were removed on 2026-12-24 at the user's request.
- Use a server-held Gemini key for the initial learning environment. Do not require a provider key in the browser. Host PostgreSQL/pgvector and private file storage separately from API replicas.
- Local Docker is optional for code and unit tests. A disposable Docker Compose project was started for migration, queue, and synthetic Gemini-backed RAG checks. The private S3 bucket, ECR repositories, EKS cluster, and RDS instance exist. Keep keys in the Git-ignored root `.env` for Compose, not in `.env.example` or the frontend.

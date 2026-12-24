# Document RAG product plan

Decision recorded: 2026-12-24. This plan supersedes the workflow-builder sections of `architecture-roadmap.md`. Keep `frontend/` and `backend/` in this repository with separate builds and deployments. The repository's Git history retains the old builder; the application will become a document library and source-grounded chat product.

Publication decision: overhaul the existing GitHub `GenAI-Stack` repository. Develop and verify on `refactor/architecture-and-storage`, then push that branch to the existing `origin`; the old workflow builder remains available in Git history. The resume should identify the finished project as “GenAI-Stack — Evidence-first Document RAG.” Review tracked files and Git history for secrets before publishing.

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
  App.jsx        # protected routes
  features/auth/ # auth provider and sign-in
  features/workspace/ # document library and chat screen
  lib/           # API client and optional telemetry
```

## Phases and exit checks

| Phase | State | Exit check |
| --- | --- | --- |
| 1. Backend foundation | In progress | Initial Alembic SQL, clean dependency install, Argon2 auth/session tests pass; live PostgreSQL migration still needs verification |
| 2. Replace builder domain | Complete in code | No workflow tables/routes/UI; chats select owned documents; old builder code removed |
| 3. Durable ingestion | In progress | Local/S3 adapters, signed S3 upload with verified completion, Celery/Redis task queue, Beat recovery and abandoned-upload cleanup, status/retry and chunking version implemented; live broker/S3 and document versioning pending |
| 4. Retrieval and grounded answers | In progress | Owner/document filters and source IDs tested; retrieval quality and abstention calibration pending |
| 5. Evaluation | In progress | Recall@k/MRR runner and two-case fixture exist; reviewed benchmark and answer-quality evaluation pending |
| 6. Performance and operations | In progress | Structured logs and optional Sentry/OTLP wired; usage/cost, rate limits and load results pending |
| 7. Frontend and deployment | In progress | New document/chat UI builds and lints; live end-to-end and cloud deployment pending |
| 8. Resume evidence | Planned | Measured baseline and improvement report with dataset size, method, tradeoffs, and reproducible commands |

## Measurement rules

- Retrieval Recall@k asks whether the labeled supporting chunk appears in the top k; MRR describes its rank. Measure with a held-out set and report k and sample size.
- Answer correctness and faithfulness are separate: a plausible answer may lack support. Use reviewed reference answers and citations, not a single vague “accuracy” number.
- Report latency p50 and p95, model usage cost, error rate, and ingestion time using the same test configuration when comparing changes.
- Never invent resume metrics. Record dataset version, model, chunk size, embedding model, search mode, and run date alongside every result.

## Immediate changes

- Verify the new signed S3 upload against a private bucket after the AWS Free plan check. Configure browser CORS, least-privilege workload permissions, and staging-object lifecycle cleanup when that bucket is available. The code and fake-S3 tests are present; no bucket or cloud configuration was changed.
- Verify Alembic migration and full upload → worker → pgvector → chat path against a disposable live PostgreSQL/pgvector database.
- Run an end-to-end Celery/Redis test with a live broker and worker, then benchmark ingestion throughput, p95 queue wait, and failure recovery before claiming any user capacity on a resume. The current tests use a fake broker and do not prove a 1,000-user load.
- Verify the S3 adapter against a private bucket only after the AWS Free plan guardrail and a deployment estimate; no cloud resources were created during this refactor. Add document versioning and a larger labeled benchmark before reporting any quality score.
- Keep the first database migration as a new baseline because the user confirmed no existing PostgreSQL database or Chroma data needs migration. Local Chroma data and local uploads were removed on 2026-12-24 at the user's request.
- Use a server-held Gemini key for the initial learning environment. Do not require a provider key in the browser. Host PostgreSQL/pgvector and private file storage separately from API replicas.
- Local Docker is optional for code and unit tests. A real PostgreSQL/pgvector instance is required to verify migrations, vector queries, and the full upload-to-answer flow. No live stack or AWS resources were started for these checks.

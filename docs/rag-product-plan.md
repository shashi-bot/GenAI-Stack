# Document RAG product plan

Decision recorded: 2026-12-24. This plan supersedes the workflow-builder sections of `architecture-roadmap.md`. Keep `frontend/` and `backend/` in this repository with separate builds and deployments. The repository's Git history retains the old builder; the application will become a document library and source-grounded chat product.

Publication decision: overhaul the existing GitHub `GenAI-Stack` repository. Develop and verify on `refactor/architecture-and-storage`, then push that branch to the existing `origin`; the old workflow builder remains available in Git history. The resume should identify the finished project as “GenAI-Stack — Evidence-first Document RAG.” Review tracked files and Git history for secrets before publishing.

## Why this scope

The current resume already demonstrates workflow orchestration in the Toflow role. The project should demonstrate complementary AI engineering depth: ingestion, retrieval, evaluation, grounded generation, reliability, observability, and cost control. Do not put a score on the resume until a repeatable evaluation produces it.

## Product behavior

1. A signed-in user uploads PDF, DOCX, or TXT files to a private document library. The API stores metadata, an owner ID, and the original file in durable object storage. Upload is independent of chat.
2. An ingestion job extracts text, records a document version, chunks the text, creates embeddings once for that version, and writes chunks/vectors to PostgreSQL with pgvector. The UI shows queued, processing, ready, and failed states with a retry action.
3. A user creates a chat, chooses one or more documents (or a reusable collection), and can change that selection later. A question only searches the chosen documents owned by that user.
4. The API retrieves relevant chunks, optionally reranks, builds a grounded prompt with source IDs, and returns an answer with citations. It says when evidence is insufficient. It records token use, latency, model and retrieval versions, errors, and feedback without logging sensitive document or prompt content.
5. A developer evaluation set contains answerable, unanswerable, multi-document, and tenant-isolation cases. A repeatable command compares retrieval and answer quality across configurations.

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
  storage.py     # local development and private object storage adapter
frontend/src/
  app/           # routes, auth provider, API client
  features/documents/
  features/chat/
  features/evaluation/  # developer-facing report, if useful
```

## Phases and exit checks

| Phase | State | Exit check |
| --- | --- | --- |
| 1. Backend foundation | In progress | One initial Alembic migration, auth/session tests, owner-scoped data access, separate API container |
| 2. Replace builder domain | Planned | No workflow tables/routes/UI; chats select owned documents; old builder code removed |
| 3. Durable ingestion | Planned | Upload, extraction, status/retry, chunking version, idempotent indexing; file and vectors survive restart |
| 4. Retrieval and grounded answers | Planned | Owner/document filters, sources linked to chunks, abstention on missing evidence, deterministic failure behavior |
| 5. Evaluation | Planned | Versioned dataset and repeatable scripts; retrieval Recall@k/MRR, citation precision, answer correctness/faithfulness with reviewed labels |
| 6. Performance and operations | Planned | p50/p95 latency, token cost, structured logs, Sentry errors, OpenTelemetry traces, rate and size limits, service tests |
| 7. Frontend and deployment | Planned | Document library and chat UI, protected routes, independent builds, safe AWS deployment estimate before provisioning |
| 8. Resume evidence | Planned | Measured baseline and improvement report with dataset size, method, tradeoffs, and reproducible commands |

## Measurement rules

- Retrieval Recall@k asks whether the labeled supporting chunk appears in the top k; MRR describes its rank. Measure with a held-out set and report k and sample size.
- Answer correctness and faithfulness are separate: a plausible answer may lack support. Use reviewed reference answers and citations, not a single vague “accuracy” number.
- Report latency p50 and p95, model usage cost, error rate, and ingestion time using the same test configuration when comparing changes.
- Never invent resume metrics. Record dataset version, model, chunk size, embedding model, search mode, and run date alongside every result.

## Immediate changes

- Finish the current backend refactor only where it serves the new domain. Remove workflow models, services, migrations, routes, and related frontend builder components in the replacement phase.
- Keep the first database migration as a new baseline because the user confirmed no existing PostgreSQL database or Chroma data needs migration. Local Chroma data and local uploads were removed on 2026-12-24 at the user's request.
- Use a server-held Gemini key for the initial learning environment. Do not require a provider key in the browser. Host PostgreSQL/pgvector and private file storage separately from API replicas.

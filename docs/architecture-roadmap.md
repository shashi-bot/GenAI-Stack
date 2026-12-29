# GenAI-Stack architecture and implementation roadmap

**Scope update (2026-12-24):** The user chose a document RAG and chat product in place of the visual workflow builder. [rag-product-plan.md](rag-product-plan.md) is the active product and implementation plan. Workflow-related sections below are retained as historical planning context and no longer define the target application.

**Frontend update (2026-12-29):** The user chose Next.js. Earlier Vite/static frontend instructions below are historical; the active layout and deployment are recorded in [rag-product-plan.md](rag-product-plan.md).

Last reviewed: 2026-12-24
Working branch: `refactor/architecture-and-storage`
Status: planning and baseline review; AWS account onboarding next

This is the living plan for the architecture cleanup. Update the status table and change log whenever a phase is started, completed, or changed. A checked item means its acceptance check has been run, not merely that code has been written.

## Goal and reference projects

Build one repository with independently deployed frontend and backend applications. Organize the backend by feature, following the useful boundaries in `/Users/shashiranjankumar/backend-api`: model, repository, service, router, and API schema. Organize the frontend around feature modules, shared UI, API client, and providers, drawing from `/Users/shashiranjankumar/toflow/web-app`. The later decision to use Next.js is recorded above.

The applications should be explainable in an interview: each external dependency has an adapter, each persistence change has a migration, and each document or workflow operation enforces user ownership.

## Target shape

```text
GenAi-Stack/
├── backend/
│   ├── app/
│   │   ├── core/                 # config, database session, auth, logging, telemetry
│   │   ├── modules/
│   │   │   ├── users/
│   │   │   ├── documents/
│   │   │   ├── retrieval/
│   │   │   ├── workflows/
│   │   │   └── chat/
│   │   └── integrations/         # object storage, LLM, embeddings, web search
│   ├── alembic/versions/
│   ├── tests/
│   ├── Dockerfile
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── app/                  # route setup and providers
│   │   ├── modules/              # auth, documents, workflows, chat
│   │   ├── components/           # reusable presentation components
│   │   └── lib/                  # API client, telemetry, shared utilities
│   ├── .env.example
│   ├── Dockerfile
│   └── kubernetes/
├── docs/
├── kubernetes/                  # shared Kustomize overlays and ingress
└── compose.yaml                 # local development only
```

The current `frontend/` directory already supplies the right package boundary. Its deployment must stop depending on the backend container. The backend must stop serving the SPA.

## Phase status

| Phase | State | Exit evidence |
| --- | --- | --- |
| 0. Baseline and decisions | In progress | Existing changes recorded; reference apps reviewed; architecture choices documented |
| 1. Independent apps and local setup | Planned | Backend and frontend build separately; local compose and env examples work |
| 2. Backend module and migration structure | Planned | Feature modules, repositories, one DB session boundary; Alembic is sole schema writer |
| 3. Authentication and authorization | Waiting on auth choice | Login, session lifecycle, protected UI and owner scoped APIs verified |
| 4. Hosted persistence and retrieval | Planned | PostgreSQL/pgvector and object storage survive restart; retrieval is owner scoped |
| 5. Model providers and workflow execution | Planned | Server held credentials, free tier model adapter, deterministic workflow execution, citations |
| 6. Frontend feature structure | Planned | Feature modules and API client work against separately deployed API |
| 7. Logging and observability | Planned | Correlated request logs, Sentry errors/logs, OpenTelemetry traces across browser and API |
| 8. Tests, CI, and AWS deployment | Planned | Meaningful integration tests, migration check, separate images and Kubernetes deployment runbooks |

## Phase 0 — Baseline and decisions

- [x] Create branch without discarding existing uncommitted work.
- [x] Inspect GenAI-Stack routes, services, models, Docker files, and frontend API client.
- [x] Inspect CRM backend modules, auth/session design, database session, Alembic, logging, and Sentry.
- [x] Inspect Toflow web app feature layout, protected pages, auth, and client Sentry setup.
- [x] Record current behavior with backend and frontend build/test commands.
- [ ] Decide auth feature scope: retain email/password with persisted sessions, or add email code/Google and workspaces.
- [ ] Confirm production API host and frontend host when deployment accounts are available.
- [x] Confirm the new AWS project is on the active Free plan, including credit balance and expiry.
- [ ] Enable MFA for the AWS Builder ID to protect project access.
- [ ] Optionally add a cost budget to monitor credit consumption and complete AWS's credit-earning budget activity; it is not needed to prevent out-of-pocket charges while the project remains on the Free plan.
- [x] Install AWS CLI v2 and Agent Toolkit for AWS; connect the `aws-project` profile to the user's project in `ap-south-1`.

Existing checkout had uncommitted changes before this branch was created: `backend/main.py`, `backend/models.py`, `frontend/vite.config.js`, deleted old backend Docker/compose files, and new root Docker/compose files. Preserve and reconcile these changes deliberately.

Baseline on 2026-12-24: `npm run build` in `frontend/` succeeds, with a bundle size warning (main JS about 644 kB). `backend/venv/bin/python -m pytest -q` finds no tests (exit 5). `git diff --check` reports trailing spaces in pre-existing changes to `backend/main.py` and `backend/models.py`.

## Phase 1 — Independent apps and local setup

- Make `backend/` a deployable API package with its own Dockerfile, dependency file, `.env.example`, and health/readiness endpoints.
- Keep `frontend/` independently buildable and deployable as a static Vite app with its own container image. Use `VITE_API_URL` for API origin; no secrets in Vite variables.
- Make root Compose a local integration environment only. Start PostgreSQL with pgvector and the API; run the frontend separately or as its own service.
- Remove backend SPA/static catch-all routes and the combined production image after reconciling existing user changes.
- Add a root README quick start with exact backend, frontend, and migration commands.

**Acceptance:** backend container runs without frontend build output; frontend build needs no backend filesystem; CORS permits only configured frontend origins; health check does not require model credentials.

## Phase 2 — Backend modules and Alembic

- Move global `models.py`, `schemas.py`, `routers/`, and `services/` into feature modules. Keep imports explicit and avoid compatibility shims after migration.
- Put SQL queries in repositories, business rules and orchestration in services, HTTP parsing in routers, and provider calls in integrations.
- Keep one engine/session factory in `app/core/db.py`; size its pool for a small hosted PostgreSQL plan rather than copying the CRM pool size.
- Keep Alembic at `backend/alembic`; its `env.py` imports all feature models and uses the configured database URL. Remove `Base.metadata.create_all()` from API startup.
- Match Toflow's startup script: each API container runs `alembic upgrade head` and starts Uvicorn/Gunicorn only after it succeeds. Start with one API replica; verify concurrent startup behavior before increasing replicas.
- Add incremental, reviewed migrations with explicit `upgrade` and `downgrade`. Preserve existing data or document a required backfill before making a column non-null.

**Acceptance:** container startup applies pending Alembic migrations on an empty database and an existing schema; no `create_all()` runs; model metadata and migration head agree; a failed migration prevents the API server from starting.

## Phase 3 — Auth and ownership

- Align module boundaries with the CRM backend (`auth` router/service/repository/entities) and frontend auth module/provider/protected routes.
- Resolve the pending auth choice before implementing login method. A Vite SPA cannot reuse NextAuth's Next.js server code directly.
- Do not ship the development JWT secret. Use short lived access tokens, a persisted revocable session or refresh mechanism, logout, and clear error behavior.
- Scope documents, embeddings, workflows, executions, and chat sessions to the authenticated owner in repository queries, including retrieval before the LLM sees any chunk.
- Keep provider API keys on the backend; never store them in workflow JSON, query parameters, browser storage, or logs. Provide a safe migration/scrub path for old workflows.

**Acceptance:** one user's document IDs and workflow IDs return 404 for another user; logout invalidates the session; expired credentials redirect cleanly; saved workflows contain no credentials.

## Phase 4 — PostgreSQL, pgvector, and uploads

Budget-first hosted choice remains Supabase Free for PostgreSQL, pgvector, and private Storage until AWS account eligibility and a full monthly cost estimate are known. Use ordinary SQLAlchemy/PostgreSQL connectivity and an object storage adapter. If an AWS-only deployment is selected, use PostgreSQL with pgvector on RDS or EC2 and S3 for uploads; this is credit funded rather than permanently free. Local development uses PostgreSQL with pgvector and a local file adapter.

- Add `owner_id` and storage object key to documents through Alembic, with a safe backfill plan for existing rows.
- Store raw files in a private bucket. Extract PDF/DOCX/TXT text after validating actual file size and content type. Make upload/delete/reprocess failures recoverable.
- Replace Chroma and JSON vector fallback with one pgvector backed retrieval path. Fix embedding dimensions for a selected model; record the model and chunking version with each vector.
- Chunk, embed, and index once per document version. Do not regenerate embeddings during every chat request.
- Add retrieval evaluation fixtures for known questions, citations, and tenant isolation. Add an index only after measuring the exact search baseline.

**Acceptance:** uploads and vectors persist after API restart; a document can be reprocessed; deletion removes file and vectors; retrieval cannot cross users; measured retrieval results are recorded.

## Phase 5 — LLM and workflow execution

- Add an interface for chat and embedding providers. Cloudflare Workers AI is no longer the default. Use an eligible Gemini API free-tier project for the first learning deployment (Flash-Lite chat plus Gemini Embedding), with provider/model identifiers configurable and server credentials private. Keep Bedrock as a separately budgeted AWS learning option.
- Make workflow validation use the same node type names as the React builder. Execute a validated DAG in topological order, once per node, with bounded input size and clear errors.
- Pass retrieved chunks as untrusted context, require source references, and report an answer failure when no usable evidence or provider response exists.
- Track per execution status, timing, model, token/neuron usage when available, and failure reason without recording prompts or document text in logs.

**Acceptance:** query-only and document-backed workflows run; duplicate edges do not duplicate model calls; provider outage produces a failed execution record; citations map to stored chunks.

## Phase 6 — Frontend organization

- Keep React/Vite and the current visual workflow builder. Move related UI, hooks, and API functions into `modules/auth`, `modules/documents`, `modules/workflows`, and `modules/chat`.
- Keep reusable controls in `components` and transport/telemetry in `lib`. Avoid copying Next.js App Router or NextAuth code into a Vite SPA.
- Centralize API response handling, authorization state, loading/error UI, and the configured API origin. Remove code that assumes Axios responses are both wrapped and unwrapped.
- Remove API key fields from workflow nodes. Show backend model availability and document indexing state instead.

**Acceptance:** build and lint pass; registration/login, upload, workflow save/load, chat, and logout work against the separate API.

## Phase 7 — Logging, Sentry, and OpenTelemetry

- Backend: structured JSON logs with request ID, route template, status, duration, and trace ID. Do not log request/response bodies, bearer tokens, passwords, prompts, document text, or provider keys.
- Backend: initialize Sentry from `SENTRY_DSN` for exceptions and application logs; disable default PII and use a configurable sample rate. Initialize OpenTelemetry for FastAPI, HTTP client, and SQL spans, exporting OTLP only when an endpoint is configured.
- Frontend: initialize Sentry React from `VITE_SENTRY_DSN` for errors and optional performance capture. Initialize browser OpenTelemetry from a configured OTLP endpoint, instrument fetch/XHR to the API, and propagate `traceparent` only to the configured API origin.
- Configure API CORS for `traceparent`, `tracestate`, and `x-request-id`; ensure collector CORS and ingestion credentials are safe for a public browser.
- Use one trace pipeline per runtime. Avoid double-instrumenting the same requests with Sentry performance and OpenTelemetry automatic spans.

**Acceptance:** a browser action can be followed by trace ID through API, database and provider calls; an intentional test error appears in the configured Sentry project; logs contain no sensitive payloads; disabled telemetry sends no events.

## Phase 8 — Validation and deployment

- Add API tests for auth/ownership, migration upgrade, upload lifecycle, vector search, and workflow execution with fake model/storage adapters. Add a small frontend smoke test for auth and workflow loading.
- CI runs lint, backend tests, migration checks, and frontend build separately.
- Build separate backend and frontend images and Kubernetes Deployments/Services, following the useful Kustomize and Traefik patterns in the CRM backend and Toflow web app. Keep one small dev overlay first; add stage/prod only when needed.
- Compare two AWS Kubernetes options before deployment: managed EKS for production practice, or single-node K3s on EC2 for a lower-cost learning environment. EKS standard control plane is $0.10/hour (~$73 for 730 hours) before nodes, storage, public IPs, load balancers, and data transfer. K3s has no EKS control-plane fee but still needs enough EC2 capacity; its documented server minimum is 2 cores and 2 GB RAM before this application's workloads.
- Use ECR for container images and AWS Systems Manager Parameter Store for server secrets, following the reference repositories' intent. Prefer GitHub OIDC to static AWS keys when setting up CI. Keep Kubernetes Secrets out of Git.
- Build and check manifests locally before using AWS: one API Deployment, Service, health probes, resource requests, and a dev Kustomize overlay. Add frontend, ingress, and environment overlays only after the basic API path works.
- Create hosted database and private upload bucket, set API secrets, deploy containers that run Alembic at startup, set public frontend config at build time, then run smoke checks. No real cloud resources are created until account access, an actual cost estimate, and deployment approval are available.
- Add operations notes for backup/export, provider quota exhaustion, Sentry alert routing, and rollback.

**Acceptance:** each application can deploy independently; smoke checks cover login, upload, retrieval and chat; rollback steps are documented and tested.

## Open decisions

1. **Auth scope:** user response pending. Default implementation assumption is email/password with persisted sessions, matching CRM boundaries without adding email delivery or Google OAuth.
2. **AWS Kubernetes:** decide between EKS and EC2/K3s after checking the account's actual free eligibility and expected runtime cost. The CRM and Toflow workflows use ECR, `kubectl`, Kustomize, Traefik and a kubeconfig; the files do not by themselves prove the cluster is EKS. Their production manifests ask for two API pods at 1 GiB each plus two web pods at 256 MiB each, so copying their resource counts onto a small EC2 instance would not fit.
3. **Telemetry backend:** Sentry is chosen for errors/logs. An OTLP collector or vendor endpoint is needed for OpenTelemetry traces; decide where it runs before enabling browser export.
4. **Existing data:** current PostgreSQL and local Chroma/uploads may contain data. Inspect before destructive migrations or deletion. Do not infer that an empty local checkout means empty production data.
5. **Model provider:** verify actual Gemini free-tier eligibility and per-model limits in the user's AI Studio project before activation. Gemini free-tier content may be used to improve Google's products, so use only non-sensitive test documents. Bedrock model inference is usage-priced; eligible AWS credits may cover it for a limited time. GitHub Models was retired on July 30, 2026, so the repository's current GitHub chat and embedding clients must be removed or replaced.

### Model cost evidence, checked 2026-12-24

- [Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/): inference prices vary by model and token usage.
- [Gemini API pricing](https://aistudio.google.com/docs/pricing): free-tier input/output for `gemini-3.1-flash-lite` and free-tier embedding input for `gemini-embedding-001`; free-tier content may be used to improve products.
- [Gemini API rate limits](https://aistudio.google.com/docs/rate-limits): limits vary by model and project; inspect the active limits in AI Studio.
- [GitHub Models retirement](https://docs.github.com/en/github-models): inference API unavailable since July 30, 2026.

### AWS cost evidence, checked 2026-12-24

- [AWS EKS pricing](https://aws.amazon.com/eks/pricing/): standard Kubernetes support costs $0.10 per cluster-hour, plus worker resources.
- [AWS Free Tier](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier.html): eligible new accounts start with $100 credit, may earn more, and the free account plan lasts at most six months.
- [K3s requirements](https://docs.k3s.io/installation/requirements): server minimum is 2 CPU cores and 2 GB RAM. A real workload needs more headroom.
- [Amazon ECR pricing](https://aws.amazon.com/ecr/pricing/): private image storage has a limited new-customer allowance; public repositories have a different allowance.
- [Amazon S3 FAQ](https://aws.amazon.com/s3/faqs/): new-customer S3 storage and request allowances are time limited.

Do not call EKS or an always-on Kubernetes application “free.” Calculate region-specific EC2, EBS, IP, image storage, ingress, database, object storage, and telemetry costs before creating resources.

### Budget policy for the learning environment

1. Check whether the actual AWS account is on a Free or Paid plan, its credit balance, expiration date, and service eligibility. Do not estimate from a new-account offer if this account already exists.
2. Prepare a region-specific estimate before provisioning: `running hours × (EC2 + EKS if used + load balancer + NAT + public IP after allowances) + EBS + database + storage/requests + inference + telemetry`.
3. Default to a single-node K3s lab with one frontend and one API replica. Keep hosted data outside the node so the EC2 instance can be stopped when unused. Do not create EKS, NAT Gateway, ALB, or RDS merely to match the reference repositories.
4. Put billing alerts at low thresholds and review Cost Explorer by service and Region. On a Paid plan, alerts alone are not a spending cap. Check credit usage and resources after every deployment session.
5. Stop EC2 between study sessions and verify that it is stopped. EBS and other retained resources can continue to incur charges. Delete unused images, volumes, load balancers, IPs, and test databases only after their data is backed up or confirmed disposable.
6. If the goal is maximum calendar duration, remember the new AWS Free account plan ends after six months or when credits run out, whichever comes first. Running only occasionally stretches credits but cannot extend that plan beyond six months.

### Free plan conversion guardrail

The project owner wants to stay on the Free plan. [AWS's plan documentation](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) lists automatic conversion to Paid if a Free project joins AWS Organizations, sets up an AWS Control Tower landing zone, joins AWS Partner Network, creates a Professional Services contract, enrolls in an Enterprise Agreement, purchases an AWS Skill Builder Team subscription, or designates the AWS account HIPAA or SEC compliant. [Advanced features](https://docs.aws.amazon.com/accounts/latest/reference/activate-advanced-features.html) require upgrading to Paid first. The new AWS experience already creates an AWS-managed organization for its projects; do not manually enroll in, join, or administer AWS Organizations to build this application.

Before any AWS resource-changing operation, check `GetAccountPlanState` through AWS MCP and require `FREE` plus `ACTIVE`; recheck after deployment. Stop if a workflow asks for **Upgrade**, **Activate advanced features**, or a paid-only service. Do not mistake the credit balance for a spending cap on Paid. Supported EC2, EKS, RDS, S3, ECR, and Bedrock usage can consume credits while the Free plan remains active; when the Free plan expires or credits run out, AWS closes the project unless the owner chooses to upgrade. A budget or payment mandate alone is not on AWS's automatic-conversion list. Keep this guardrail in root `AGENTS.md` and add a deployment preflight check before shipping infrastructure automation.

### New account onboarding and credit activities

The user has no AWS account yet. Use [AWS's new sign-up experience](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html) with the **Free plan** and a single project/Region for this learning deployment. This path uses an AWS Builder ID and project access; its security and CLI steps differ from the older root-user sign-up flow. Do not activate advanced features or upgrade to Paid merely to follow an older tutorial. The [supported-service list](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html) includes EC2, EKS, ECR, RDS, S3, and Bedrock on the Free plan; inclusion means access, not zero usage cost.

1. Complete sign-up personally in the browser, including any identity verification requested by AWS. Never put sign-in codes or payment details in this repository or chat.
2. Register MFA in AWS Settings and keep the account recovery method safe. Open Billing/Settings and record the Free plan status, $100 starting credit, expiration, and chosen Region. Do not store account IDs or credentials in the roadmap.
3. In Console Home, open **Explore AWS** and filter to **Earn AWS credits**. AWS currently awards $20 for each completed activity, up to $100 additional credit. Start with **Set up a cost budget using AWS Budgets** from that widget. In Billing and Cost Management choose **Budgets → Create budget → Use a template (simplified) → Monthly cost budget**, enter a unique name, **USD 100** (the amount in [AWS's tutorial](https://docs.aws.amazon.com/hands-on/latest/control-your-costs-free-tier-budgets/control-your-costs-free-tier-budgets.html)), and the user's own alert email, then create it. The amount is an alert threshold, not a payment authorization. Verify the budget exists and the credit appears in Billing/Credits; AWS says it can take up to 30 minutes. Do EC2, Bedrock, Lambda, and RDS activities when each is useful for this project. Follow each widget activity's exact completion instructions and date; some activities incur usage that consumes credits.
4. Optionally set a low monthly cost budget with email alerts to monitor credit use and complete the credit-earning activity. On an active Free plan, the budget is not needed to prevent out-of-pocket charges. Inspect Free Tier usage and credit balance after lab sessions so the project does not unexpectedly exhaust credits and pause. A budget is an alert, not a universal stop switch. Avoid always-on EKS and databases until a region-specific estimate and a reason to run them exist.
5. After account creation, install AWS CLI v2 and use the new sign-in flow (`aws login`) for local development. Keep credentials out of Git and do not create long-lived access keys for the application or CI.

Toolkit setup on 2026-12-24: AWS CLI v2.44.8 was installed locally; browser sign-in for the named `aws-project` profile succeeded; `sts get-caller-identity` succeeded; `aws configure agent-toolkit` installed 26 default skills and configured AWS MCP for Codex, Claude Code, and Windsurf. Each generated MCP entry was set to `AWS_MCP_PROXY_PROFILES=aws-project`. The Agent Toolkit skill catalog query succeeded with 138 available skills. The toolkit endpoint uses `us-east-1`; application resources remain in the project's selected Region, `ap-south-1`. AWS starter rules were saved in root `AGENTS.md`. No application resources have been provisioned. To use the AWS MCP connection, restart the AI tool; Codex's automatic skill update hook also requires the user to trust it with `/hooks`.

The read-only Free Tier plan check returned `FREE` and `ACTIVE`, with $100 remaining and a plan expiration of 2027-06-24 UTC. MFA and a cost budget have not yet been verified.

[AWS plan comparison](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) and [credit activity details](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans-activities.html) were checked on 2026-12-24. Free plan expires after six months or when its credits are depleted. Its use of AWS-managed projects/organizations does not require manually joining another AWS Organization, which would end eligibility for earning further activity credits.

## Change log

- 2026-12-24: Created roadmap after inspecting GenAI-Stack, CRM backend, and Toflow web app. No implementation phase marked complete.
- 2026-12-24: Recorded frontend build, empty backend test suite, and existing whitespace findings as the phase 0 baseline.
- 2026-12-24: Switched deployment research to AWS. Added EKS versus EC2/K3s decision, separate Kubernetes workloads, and AWS cost gate. Removed Cloudflare as the default hosting and model provider.
- 2026-12-24: Added a budget policy for estimating hourly costs, stopping the lab, and tracking credits before deployment.
- 2026-12-24: Marked GitHub Models as retired and chose Gemini free-tier chat/embeddings as the first provider candidate, with Bedrock reserved for metered AWS practice.
- 2026-12-24: Traced Toflow backend from Compose through Alembic, Docker, ECR, GitHub Actions, and Kustomize.
- 2026-12-24: User chose Toflow's migration startup pattern. Each API container will run `alembic upgrade head` before serving; initial Kubernetes setup uses one API replica.
- 2026-12-24: User confirmed no AWS account. Added new Free plan account onboarding and the five $20 Explore AWS credit activities relevant to this project.
- 2026-12-24: Connected AWS CLI and Agent Toolkit to the user's new AWS project in ap-south-1; verified temporary credentials and the skill catalog. Budget and MFA remain unchecked.
- 2026-12-24: Verified the project is active on the Free plan with $100 credit. Clarified that an AWS budget is optional for charge prevention on the Free plan; it monitors credit consumption and can earn an activity credit. MFA remains recommended for project security.
- 2026-12-24: Rechecked `FREE`/`ACTIVE` with $100 through AWS MCP, documented AWS's automatic Paid conversion triggers, and added a persistent Free plan guardrail to `AGENTS.md`.

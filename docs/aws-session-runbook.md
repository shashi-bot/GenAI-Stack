# AWS session runbook

Decision recorded: 2026-12-25; updated 2026-12-30. Durable storage, ECR repositories, SSM signing keys, IAM foundations, the EKS cluster, and RDS exist. The frontend, backend, Celery worker, Celery Beat, and Redis pods are running. A frontend Network Load Balancer is healthy; public HTTPS routing awaits CloudFront account verification. Selected Region: `ap-south-1`. Keep the AWS project on its `FREE`/`ACTIVE` plan; check `GetAccountPlanState` before and after each AWS change. Do not activate Paid or advanced features.

## Current resource inventory

| Resource | Current state |
| --- | --- |
| S3 | Private bucket `genai-stack-documents-094448887708-ap-south-1`, with public access blocked, SSE-S3, versioning, and temporary upload cleanup |
| ECR | `genai-stack-backend` and `genai-stack-frontend` repositories |
| SSM Standard SecureString | `/genai-stack/SECRET_KEY`, `/genai-stack/BFF_SESSION_KEY`, and `/genai-stack/GEMINI_API_KEY` exist. The database URL is assembled during deployment from RDS metadata and its AWS-managed secret. |
| IAM | GitHub OIDC provider; `GenAiStackGitHubDeploy`, `GenAiStackPodS3`, `GenAiStackEksCluster`, `GenAiStackEksNode`, and `GenAiStackLoadBalancerController` roles |
| GitHub | `AWS_DEPLOY_ROLE_ARN` repository variable points to the deployment role; separate frontend/backend workflows are prepared on the working branch |
| Hourly session resources | EKS cluster `genai-stack` (Kubernetes 1.36, Standard support), managed node group `genai-stack-nodes-free` with one `c7i-flex.large`, and Single-AZ RDS instance `genai-stack-db` are active. The frontend pod is running. |
| Kubernetes access | Namespace `genai-stack` exists. `GenAiStackGitHubDeploy` has `AmazonEKSAdminPolicy` scoped to this namespace, and no cluster-wide access policy. The application and load balancer controller have separate EKS Pod Identity associations. The Pod Identity Agent add-on and AWS Load Balancer Controller are running. |
| Database network | Two private subnets (`172.31.48.0/24` in `ap-south-1a`, `172.31.49.0/24` in `ap-south-1b`) form DB subnet group `genai-stack-db-private`. Security group `genai-stack-rds` allows PostgreSQL port 5432 only from the EKS cluster security group. The RDS instance is Single-AZ and not publicly accessible. |

IAM Access Analyzer validated the custom deployment and pod policies and their trust policies before attachment. The cluster and node roles use AWS managed EKS policies. The node role carries the VPC CNI policy for the first small session; a separate CNI role would narrow permissions further. The three public subnets have `kubernetes.io/role/elb=1` and `kubernetes.io/cluster/genai-stack=shared` tags for discovery. The node group has minimum, desired, and maximum size one. Kubernetes namespace creation is a one-time cluster preparation step; deployment workflows apply only namespaced resources. AWS rejected `t3.medium` because it is not eligible on this account's Free plan, so that failed group was removed and replaced with `c7i-flex.large`, which EC2 reports as eligible in all three selected availability zones. Eligible EC2 usage still consumes the account's credits.

## Public HTTPS route blocked on this account

On 2026-12-30, the frontend image built and pushed after the GitHub deployment role gained the repository-scoped `ecr:BatchGetImage` action. The frontend pod became ready. AWS initially rejected the Kubernetes `LoadBalancer` Service with `OperationNotPermitted: This AWS account currently does not support creating load balancers`. The Service was temporarily changed to NodePort `31354`. A later retry on the same Free plan created an internet-facing Network Load Balancer at `k8s-genaista-frontend-4846a9fdab-9741a80e141e28c9.elb.ap-south-1.amazonaws.com`. Its target became healthy and `/healthz` returned HTTP 200. This is an HTTP origin, not an authenticated public app URL. Its DNS name may change after teardown and rebuild.

CloudFront is explicitly listed for the new Free plan, but both `CreateDistribution` attempts returned `AccessDenied: Your account must be verified before you can add new CloudFront resources`. AWS Support must review the CloudFront restriction. No Paid plan or advanced feature was activated. Until then, use `kubectl -n genai-stack port-forward service/frontend 3000:80` and open `http://localhost:3000` to inspect the app locally; do not publish the load balancer's plain HTTP URL for auth.

The backend workflow completed with `PUBLIC_ORIGIN=http://localhost:3000` for internal port-forward testing. That temporary GitHub variable was removed immediately after the rollout so a future merge cannot silently deploy the wrong public origin. The running Kubernetes ConfigMap retains the local origin until a verified HTTPS URL is available. Alembic is at revision `2b1c3d4e5f60`, RDS has pgvector extension version `0.8.6`, and both backend `/ready` and frontend `/healthz` returned HTTP 200 from inside the cluster. A real browser login, upload, indexing, and chat test remain pending.

The S3 bucket initially had no CORS configuration, so a browser using `http://localhost:3000` could initiate a direct upload but could not complete the cross-origin S3 POST. A rule now allows GET and POST from `http://localhost:3000` and `http://127.0.0.1:3000`; an S3 preflight request returned HTTP 200 with the expected CORS headers. When a public HTTPS origin becomes available, add that exact origin to the bucket CORS rule before testing uploads. Recheck this rule after rebuilding storage.

The database is PostgreSQL 18.7 on one `db.t4g.micro`, 20 GiB gp3 encrypted storage, Single-AZ, with no public endpoint. RDS generates and stores its master password in AWS Secrets Manager. The backend workflow fetches the endpoint and managed secret at deploy time and writes `DATABASE_URL` directly to a namespaced Kubernetes Secret without printing the password. Single-AZ, one-day automated backup retention, and no Performance Insights or customer-managed KMS key reflect this short-lived Free plan session. Take and verify a manual snapshot before deleting RDS. The GitHub role's RDS read and secret read additions passed IAM Access Analyzer validation with zero findings.

The local `~/.kube/config` has context `genai-stack` and runs `aws eks get-token` with profile `aws-project`. It contains no static AWS key. Use `kubectl get nodes` for worker readiness, `kubectl get pods -n kube-system` for cluster components, and `kubectl get pods -n genai-stack` for application pods. After cluster recreation, regenerate this kubeconfig for the new cluster endpoint and CA.

## Decisions and boundaries

- Use **EKS for temporary sessions** of about 2–3 days. Delete the cluster and its worker nodes when the session ends. Scaling nodes or pods to zero does not stop the EKS control-plane charge. Do not leave an EKS load balancer or other session-only resources behind.
- Run FastAPI, Celery workers, and one Celery Beat scheduler as separate Kubernetes workloads. Redis is a disposable queue/cache. PostgreSQL and pgvector hold users, sessions, document metadata, chat history, chunks, and vectors; they are the source of truth for job state. Do not claim load capacity without measurements.
- Use a **private S3 bucket** as the durable document store. Keep its real uploaded objects across sessions; expire only temporary `staging/` objects by lifecycle rule. The bucket uses Block Public Access and scoped workload permissions. S3 storage and requests can consume credits while EKS is off.
- Use **RDS PostgreSQL with pgvector** during a session. Before deleting the DB instance, create a final snapshot and verify it is `available`. Keep that snapshot between sessions and restore it to a new DB instance at the next startup. A snapshot is billed by retained backup storage; the restored DB instance is billed for compute and provisioned storage. Do not leave a stopped RDS instance as a long-term cost control measure: AWS restarts it after seven days.
- Once AWS clears CloudFront verification, use its default HTTPS hostname as the public app URL and point its origin at the frontend load balancer. Next.js runs in EKS and proxies `/api/*` to the private backend Service. Authenticated request forwarding, cookies, upload CORS, and streaming still need live validation.
- On merge to `main`, CI should test and build artifacts. Since EKS is intentionally absent between sessions, a merge must **not silently recreate paid hourly resources**. A separately invoked start workflow should restore/provision a session and deploy the latest successful build. During an active session, a merge may trigger an update and smoke test. This reconciles automated deployment with intentional teardown.
- Keep infrastructure and application deployments reproducible from versioned code. Protect persistent resources from broad teardown commands. Store secrets in an appropriate AWS secret facility, not Git or image layers. The exact implementation and price estimate are pending.
- The Next.js deployment requires `/genai-stack/BFF_SESSION_KEY` as an SSM SecureString. Its workflow creates `genai-frontend-secrets` in Kubernetes. Keep this value stable across teardown/rebuild sessions so the frontend can decrypt access cookies until they expire; the backend refresh cookie can recover a session after rotation of this key. Never publish it as a `NEXT_PUBLIC_` value.

## What survives teardown

| Resource/data | Between sessions | Why / caution |
| --- | --- | --- |
| Private S3 bucket and final document objects | Keep | Reuse the same bucket; object storage and request usage continue. Do not delete it as part of cluster teardown. |
| Latest verified RDS manual/final snapshot | Keep | Restores tables, chats, vectors and migration stamps at snapshot time. Snapshot storage may incur cost. Keep at least one verified restore point. |
| RDS DB instance | Delete after verified snapshot | Avoid idle compute and provisioned storage charges. Snapshot restore creates a new endpoint. |
| EKS cluster, nodes, and Redis | Delete | These are session resources. Any queued Redis tasks are lost; job recovery must use PostgreSQL state. |
| Frontend image in ECR and future CloudFront distribution | May keep | The image persists, but the Next.js page is unavailable while EKS is deleted. CloudFront has not yet been created because AWS requires account verification. |
| EBS volumes created for session pods | Inventory; remove or explicitly retain | Kubernetes `Retain` and `Delete` reclaim policies have different results. Do not rely on an untracked volume for the only database copy. |

S3 files without their matching database snapshot do **not** restore users, document ownership, chat history, or vectors. A database snapshot without its matching S3 objects leaves document records whose files cannot be read. Keep both as one recovery set. Do not place the only PostgreSQL copy on an EKS pod volume.

## End-of-session checklist

1. **Record state and cost:** confirm `FREE`/`ACTIVE`, current credits, Region, deployed revision, RDS identifier, S3 bucket, EKS cluster, worker public DNS name, any future CloudFront distribution, and any EBS volumes. List all resources tagged for this project.
2. **Stop writes:** show maintenance or disable new uploads/chats. Let current API requests and indexing tasks finish. Stop the Beat scheduler so it cannot create new jobs. Record any unfinished document IDs for recovery.
3. **Protect the database:** create a uniquely named, dated manual/final RDS snapshot; wait for `available`; record its ID, DB engine/version, and creation time. Prefer a test restore at least once before trusting this process. Do not delete the DB if the snapshot fails or is missing.
4. **Delete transient compute:** remove EKS workloads, nodes, and cluster using the same infrastructure tool that created them. Inspect EBS volumes, public IPs, NAT gateways (if any), log groups, and other chargeable leftovers. If a later session uses a load balancer, delete and verify it separately. Do **not** delete the S3 document bucket or snapshot.
5. **Delete RDS only after step 3 succeeds:** verify the desired final snapshot is still `available` and retained. Delete the DB instance without accidentally deleting that snapshot. Record the retained snapshot and bucket in the session inventory.
6. **Verify shutdown:** use AWS inventory and Billing/Cost Explorer to confirm no EKS cluster, node, load balancer, DB instance, or unintended EBS volume remains. Recheck the Free plan status and credits. Cost data may appear with a delay.

## Start-of-session checklist

1. **Check guardrail and inventory:** confirm `FREE`/`ACTIVE`, selected Region `ap-south-1`, credit balance, retained snapshot, bucket, and current prices/estimated session cost. Stop if a console/API flow asks to upgrade to Paid or activate advanced features.
2. **Restore data:** restore RDS PostgreSQL from the selected snapshot into the intended private network. Wait for `available`; verify the restored DB has the expected schema, `vector` extension, Alembic stamp, a known document record, and its matching S3 object. Record the new DB endpoint and provide it to the application through a secret/configuration mechanism.
3. **Create session infrastructure:** provision EKS and worker nodes from versioned infrastructure definitions. Configure pod permissions for the private S3 bucket and network rules. Start Redis, one Beat scheduler, workers, and the API. Run migrations using the repository's agreed startup behavior; inspect the logs and migration stamp.
4. **Connect public traffic after AWS verification:** recreate the internet-facing frontend load balancer with the cluster, then configure CloudFront's origin to its current DNS name. Keep authenticated responses uncached, forward auth headers and cookies, and use HTTPS to the browser. Next.js proxies the same-origin `/api` path to the internal backend Service. Confirm the signed S3 upload origin and CORS rules match the CloudFront URL.
5. **Recover and verify:** reconcile jobs left pending/processing at shutdown, then smoke-test health/ready, sign-in and refresh, upload → Celery → pgvector indexing, document download, cited chat answer, streaming, and deletion. Check CloudWatch/Sentry traces and credit usage. Only then remove maintenance state.

## Interview explanation

“I separate ephemeral compute from durable data. EKS runs the API and workers only while I need the environment. S3 persists uploaded files, and an RDS snapshot persists relational data and pgvector indexes. Teardown drains writes, verifies a recoverable snapshot, removes chargeable compute and networking, and inventories leftovers. Rebuild restores the database, recreates EKS from code, reconnects the public route, and validates the full RAG path. Redis is recoverable from database job state. This reduces idle cost, but recovery takes time and data changes after the last snapshot would be lost.”

## AWS references

- [EKS pricing](https://aws.amazon.com/eks/pricing/) and [deleting a cluster](https://docs.aws.amazon.com/eks/latest/userguide/delete-cluster.html)
- [Stopping RDS and the seven-day restart](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_StopInstance.html), [deleting RDS with a final snapshot](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_DeleteInstance.html), and [RDS pricing](https://aws.amazon.com/rds/postgresql/pricing/)
- [S3 pricing](https://aws.amazon.com/s3/pricing/) and [object deletion behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/delete-objects.html)
- [CloudFront default HTTPS certificate](https://docs.aws.amazon.com/cloudfront/latest/APIReference/API_ViewerCertificate.html) and [origin request forwarding](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/controlling-origin-requests.html)
- [Free plan lifecycle](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html)
- [Services included in the new Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html)

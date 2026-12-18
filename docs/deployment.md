# Deployment

Booktures supports a single-operator instance with a persistent filesystem and SQLite catalogue. The container builds the Vite application and serves it on the same origin as the FastAPI API. Use one process and one writable volume. The production application requires HTTP Basic credentials for UI and API access; the only unauthenticated endpoint is GET /health. Require TLS at the public ingress and keep the operator password private. Shared access exposes the operator's entire library and generation quota, so issue credentials only to trusted reviewers.

## Local container

1. Install and start Docker Desktop in Linux-container mode.
2. Create .env from .env.example only if .env does not already exist and set the provider credentials, BOOKTURES_PASSWORD to a randomly generated password of at least 20 characters, and GROQ_MIN_REQUEST_INTERVAL_SECONDS=65 if working within the published 8K TPM free quota. Keep your existing .env values if configured.
3. Run 'docker compose build' and 'docker compose up -d'. Open http://127.0.0.1:8000 and authenticate with username booktures and your deployment password.
4. Check 'docker compose ps' and 'docker compose logs --tail 100'. GET /health must return a minimal healthy response. The API is mounted under /api.
5. To verify persistence, upload the original evaluation sample or another legally usable test PDF, restart the service with 'docker compose restart', and confirm the existing catalogue and page state survive. Actual illustration generation uses provider quota and requires approval.

The named booktures-data volume retains the SQLite database and binary artifacts. Do not remove the volume to redeploy. Back up the volume while no generation job is active before upgrades. Roll back by stopping the service and rebuilding a previously validated commit or immutable image tag, keeping a compatible backup of the persisted data. Never copy an active SQLite database without its associated WAL state.

## Hosting comparison (checked 2026-12-18)

| Service | Suitability |
|---|---|
| Render free | Supports Docker web services but disks are ephemeral and idle instances shut down. Suitable for a clearly labelled ephemeral demo only. |
| Render paid | Supports persistent disks and managed HTTPS. Starter compute is advertised from $7/month before disk costs. Single-instance deployment is feasible, but measure RAM use before selecting the plan. |
| Railway free/trial | Docker and persistent volume support, free volume 0.5 GB, RAM 0.5 GB and CPU 1 vCPU on Free. Trial 1 GB RAM. Limited usage credit, disk space and PDF rendering headroom make this suitable for a tiny restricted trial only. |
| Railway Hobby | $5/month minimum with usage-based resources and up to 5 GB default volume. Suitable for a small operator-only pilot if spending cap, process memory and volume growth are controlled. |

Recommendation: use the local container for a genuine live generation demo, and trial Railway for a restricted, tiny-book hosted instance only after authorizing deployment and confirming account limits. For a durable hosted portfolio, choose a paid persistent service within budget. Render Free does not meet durable storage requirements. Render paid Starter has 512 MB RAM and 0.5 CPU, with persistent SSD storage billed separately at $0.25/GB/month. Render documents HTTP response durations up to 100 minutes. Railway public HTTP requests have a 15-minute maximum with continuous transfer and a five-minute idle limit; our poll-based jobs avoid holding a single request open. Railway Serverless can sleep after five to ten minutes of no outbound traffic; keep it off for any durable active generation pilot and assess costs before starting. Both provide managed TLS. Sources: [Render pricing](https://render.com/pricing), [Render disk](https://render.com/docs/disks), [Render timeout](https://render.com/docs/render-vs-vercel-comparison), [Railway networking limits](https://docs.railway.com/networking/public-networking/specs-and-limits), [Railway sleep](https://docs.railway.com/deployments/serverless). The generation endpoint enqueues the job and the UI polls; requests need not wait for inference. Hosted restarts may interrupt active jobs, which must resume from checkpoints. Cold starts, memory and storage limits must be validated using the final instance.

Official documentation: [Render free services](https://render.com/docs/free), [Render Docker](https://render.com/hosting/docker), [Railway pricing](https://docs.railway.com/pricing), [Railway resources](https://docs.railway.com/pricing/plans), [Railway volumes](https://docs.railway.com/volumes/reference).

## Future hosted setup

Create a single Docker service from the authorized repository revision, mount one persistent volume at /data, expose container port 8000, set health path /health and exact HTTPS origin in BOOKTURES_ORIGIN, and set the provider secrets and operator password through the dashboard. Start with BOOKTURES_MAX_PAGES=30 or smaller based on storage. Keep replicas at one. Enforce TLS and review spending limits. Select a persistent plan only with approval. Verify unauthorized UI/API requests return 401, then test authenticated upload and catalogue, reboot, inspect logs and verify preserved state. No public URL has been created; the user selected the local deployment-ready package.


## Local container verification

The Docker build completed using Python 3.14.6 and Node 24 base images. In an isolated container with no AI credentials, the health endpoint returned 200, unauthenticated API access returned 401, the authenticated UI and catalogue returned 200, the sample PDF upload returned 201, and the catalogue still contained the same five-page book after restart. Log output showed successful startup and shutdown. Idle memory was 68.31 MiB, a single observation measured before generation. The user explicitly selected local deployment, so public hosting remains outside the current deployment scope.

The mounted API upload-size guard was tested with an oversized Content-Length and with a smaller declared size than the actual multipart body. FastAPI enforces the actual request-body limit before multipart parsing, and UploadManager separately checks the PDF bytes. Unexpected additional multipart fields/files are rejected. Cross-origin mutations return 403. A second Docker build with the final source and pinned opentelemetry-api 1.46.1 passed. A fresh final container reused the existing isolated volume, returned 413 for an oversized header through the mounted API, preserved the catalogue, and passed pip check. Under a 512 MiB and 1-vCPU cap, idle usage was 70.59 MiB and a separate five-page source preparation took 0.185 s with peak RSS 87,304 KiB. This single small-fixture test is not a long-book memory guarantee. Final image size was 190,613,333 bytes.


## Final code audit

The updated container build and compose configuration passed. A disposable volume verified health (200), unauthenticated catalogue (401), authenticated UI (200), oversized upload (413), cross-origin mutation (403), upload (201) and catalogue persistence after restart (200). The production gate retains its single-operator scope and local loopback binding. The GitHub Actions workflow runs Python tests and dependency checks, frontend tests/lint/build and Docker build. Its results are available in [GitHub Actions](https://github.com/durvesh-official/Booktures/actions).

The curated cached-artwork video is [available in the repository](demo/booktures-cached-walkthrough.webm).

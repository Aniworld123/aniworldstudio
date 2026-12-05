# ANIWORLD STUDIO — Cloudflare migration

## Target architecture
- **Workers**: public HTTPS entry point and reverse proxy.
- **Containers**: current FastAPI/Python application and FFmpeg runtime.
- **R2**: durable object storage for generated audio/video, uploads, and voice samples.
- **PostgreSQL**: source of truth for accounts, sessions, projects, render history, assets, and quota events.
- **Queues**: durable TTS/render job dispatch, retries, and dead-letter handling.
- **Pages**: optional static frontend hosting after separating the HTML/JS frontend from FastAPI routes.

## What this branch adds now
- Linux container image with Python 3.11, FFmpeg, and server-side Python dependencies.
- Workers gateway forwarding requests to a named Cloudflare Container.
- Wrangler configuration for a Durable Object-backed Container.
- Separate server dependency list excluding the desktop GUI package.

## Important — not production-ready yet
This is the first infrastructure slice, **not a completed migration**. The existing application still uses SQLite and local filesystem paths for user data and generated media. Container local disk is not the durable source of truth. Do not route production traffic to this image until the storage and database migration steps below are completed and tested.

## Migration phases

### Phase 1 — runtime and edge gateway
1. Build the Docker image and verify FastAPI starts on port 8000.
2. Deploy Worker/Container to Cloudflare staging.
3. Verify auth, frontend routes, API routes, upload limits, FFmpeg, and container restart behavior.

### Phase 2 — durable database
1. Introduce a repository layer for database access.
2. Migrate users, password hashes, token versions, plans, projects, project versions, render jobs/history, assets, dictionaries, and usage events from SQLite to PostgreSQL.
3. Preserve account ownership constraints and add foreign keys/indexes.
4. Use database transactions/locking for quota consumption so concurrent requests cannot exceed Free/Pro limits.
5. Provide a repeatable import tool with row counts and checksums. Never delete the source SQLite database during migration.

### Phase 3 — R2 object storage
1. Add an object-storage interface and R2 implementation using the S3-compatible API.
2. Replace local paths for uploads, generated outputs, voice samples, and user dictionaries where appropriate.
3. Store object keys and metadata in PostgreSQL; use short-lived signed URLs or authenticated streaming for private media.
4. Enforce tenant ownership before issuing downloads or deleting objects.

### Phase 4 — durable jobs
1. Replace in-process background tasks with Cloudflare Queues.
2. Persist job state in PostgreSQL and make workers idempotent.
3. Add retry/backoff, dead-letter handling, cancellation, and cleanup.
4. Keep FFmpeg inside Containers, not in short-lived Worker requests.

### Phase 5 — cutover and rollback
1. Deploy staging and run end-to-end regression tests.
2. Perform final data sync and verify counts/checksums.
3. Switch DNS/custom domain only after acceptance tests pass.
4. Keep the previous Vercel deployment and read-only backups until Cloudflare is accepted.
5. Do not merge this branch into main until the owner explicitly approves.

## Required secrets and bindings (staging first)
- APP_SESSION_SECRET — stable high-entropy secret; never commit it.
- PostgreSQL connection URL — protected runtime secret.
- R2 bucket credentials/binding — least privilege, private bucket by default.
- AI provider keys — server-side secrets only.
- Existing admin bootstrap secret — never commit it.

## Deployment notes
- Cloudflare Containers require a Workers Paid plan. The current gateway uses the Durable Object Container API directly; Cloudflare deprecated the @cloudflare/containers wrapper package in December 2026.
- First Container deployment may take several minutes to provision.
- Container local filesystem is temporary runtime storage; do not rely on it for durable user data.
- Use a staging Worker, separate staging R2 bucket, and staging database before production cutover.

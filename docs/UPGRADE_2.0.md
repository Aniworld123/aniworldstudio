# ANIWORLD STUDIO 2.0 — Upgrade work log

## Branch and release approach

- Working branch: `feature/aniworld-studio-2.0`
- Base branch: `main`
- No changes are made directly to `main`.
- This branch is an incremental hardening release, not a claim that every 2.0 roadmap item is complete.

## Changes in this iteration

### Fixed FFmpeg executable resolution

- `convert_audio_format()` previously invoked an undefined `ffmpeg_bin` variable. It now resolves the executable with `get_ffmpeg_exe()` and reports a clear error when FFmpeg is unavailable.
- `concat_audio_ffmpeg()` previously checked for FFmpeg but invoked the literal command `ffmpeg`. It now uses the resolved executable, including the bundled `imageio-ffmpeg` binary.
- Added focused unit tests for command construction, missing-FFmpeg behavior, resolved executable use, and empty concatenation input.

## Verification

Run locally or in CI:

```bash
python -m pip install -r requirements.txt pytest
python -m pytest -q
```

The GitHub connector can create commits and pull requests, but it does not execute the repository's Python test suite. CI results must be checked in the Actions tab after pushing this branch.

## Critical issues still open before public production use

The source audit found issues that require dedicated changes and regression tests:

1. Authentication includes a hard-coded administrator credential bypass in `app.py`. Remove it and rotate any credential that may have been exposed.
2. Passwords are stored with unsalted SHA-256. Migrate to Argon2id or scrypt, with a safe legacy-hash migration path.
3. The first self-registered account is automatically granted the administrator role. Replace this with an explicit, one-time bootstrap process.
4. Administrative endpoints currently lack per-user role/session authorization. Add server-validated sessions and role-based authorization to every admin route.
5. Vercel's `/tmp` storage is ephemeral. Move database and generated assets to durable managed services before relying on persistence.
6. Render jobs are process-local asyncio tasks. Use a durable worker/queue for serverless or multi-instance deployments.
7. Voice cloning currently stores the uploaded sample and returns `saved_local`; it is not an implemented voice-cloning inference pipeline.

These are intentionally documented rather than hidden behind a superficial "security complete" claim. Do not deploy the current application publicly until the authentication and authorization issues are resolved.

## Next implementation milestones

- P0: Authentication/session redesign, admin RBAC, password migration, registration bootstrap.
- P0: Durable database and object storage adapter.
- P1: Durable render queue, upload/download ownership checks, resource quotas.
- P1: Frontend workspace redesign and project ownership model.
- P2: AI Content, Image, and Video Studio workflows.


## Security hardening — implemented in this branch

- Removed the hard-coded `anworld/aniworld` administrator password bypass.
- New registrations always receive the `user` role. First-user automatic administrator escalation is removed.
- Passwords are stored using salted scrypt (stdlib); existing SHA-256 hashes are upgraded after a successful login.
- Login issues a signed, expiring bearer token. `GET /api/auth/me` validates the token and reloads the current role and lock state from SQLite.
- Both administrator user-list routes and the account lock toggle now require a database-backed administrator role.
- Added one-time administrator bootstrap through `POST /api/auth/bootstrap-admin`, requiring the `X-Bootstrap-Token` header and `ADMIN_BOOTSTRAP_TOKEN` environment variable. It refuses to create a second administrator.
- Added schema migration for existing `is_locked` and `ai_quota` columns.

### Required deployment configuration

Set these environment variables before deployment:

- `APP_SESSION_SECRET`: a high-entropy, persistent secret (at least 32 random bytes). On Vercel the application now refuses to start without it.
- `ADMIN_BOOTSTRAP_TOKEN`: a separate high-entropy one-time bootstrap secret. Remove it from the deployment environment immediately after creating the first administrator.

Create the initial administrator by sending `POST /api/auth/bootstrap-admin` with JSON `{"username":"...","password":"..." }` and header `X-Bootstrap-Token: ...`. Use a unique password of at least 12 characters. Then remove `ADMIN_BOOTSTRAP_TOKEN`.

### Client integration

After login, store `access_token` using an appropriately protected client-side strategy and send `Authorization: Bearer <token>` to `/api/auth/me` and the protected `/api/admin/*` endpoints. Never store the bootstrap token in the frontend.

### Remaining security work — do not consider the application fully secured

- Most non-admin application APIs (TTS, projects, history, dictionary, uploads, cloning, jobs, AI, music and production) are still public and need user authentication, ownership checks and quotas before a multi-user public launch.
- The current bearer token is stateless; implement revocation/refresh or a server-side session store before a higher-assurance deployment.
- Add rate limiting, login throttling, audit logs, CSRF strategy if cookie auth is introduced, and secret rotation.
- Ensure all production deployments (not only Vercel) explicitly configure `APP_SESSION_SECRET`; local development fallback secrets are ephemeral.
- Review CORS, trusted hosts, HTTPS enforcement, upload scanning and storage permissions.


## Multi-tenant API security — implemented in the feature branch

- A FastAPI middleware now requires a valid bearer token for every `/api/*` route except registration, login and the one-time bootstrap endpoint. This includes system metadata, voices, AI model/status endpoints, audio/video processing, projects, jobs, history, dictionaries, voice-clone listing and administrative APIs.
- Session tokens carry a version number. Logout and administrator account-lock changes increment the database version and invalidate previously issued tokens.
- Projects and project versions are queried and written only under the authenticated account. Existing projects with no owner are intentionally quarantined (not assigned to the first account).
- Render jobs carry an owner ID; job status is visible only to the owning account. Existing jobs without an owner are not exposed.
- Render history is filtered by owner. Existing history rows without an owner remain inaccessible.
- Generated files are registered in an owner-to-asset table. Both history downloads and the new `GET /api/assets/{filename}` endpoint verify ownership before serving a file.
- Pronunciation dictionaries are stored under per-account directories.
- Voice-clone samples are stored under per-account directories.
- The browser attaches its session token to protected API calls and validates the current session on page restoration. Logout invalidates the server-side token version.

### Data migration and compatibility

Existing project, render-job and history rows created before tenant ownership was added have a null owner. They are deliberately not assigned to an arbitrary user; this prevents accidental data disclosure during migration. An explicit reviewed ownership-import procedure is required if legacy records must be retained.

The existing shared upload scratch directory is used only for short-lived request processing. Persistent voice-clone samples are moved into the authenticated user's directory. Generated downloadable assets are owner-indexed before they can be retrieved through the asset API.

### Remaining production hardening

- Add per-account quotas, rate limits and abuse controls for expensive AI/TTS/render routes.
- Add durable shared object storage and a distributed job queue for multi-instance deployment; the current local filesystem and in-process task scheduling are not a SaaS-grade storage/queue architecture.
- Add automated retention, backup/restore, audit events and security monitoring.
- Review all deployment environments for persistent `APP_SESSION_SECRET`, HTTPS, trusted hosts and explicit CORS allowlists.
- Perform an independent security review and deployment-specific penetration test before opening public registration.

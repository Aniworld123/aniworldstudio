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

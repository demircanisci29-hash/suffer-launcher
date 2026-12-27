# Suffer Cloud

A self-hosted sync + backup service for Suffer Launcher. **No cloud is ever contacted until you enter a server address and sign in.**
If no server is configured the Cloud Sync page says so and every cloud feature stays off.

## What is synced – and what never is
| Synced automatically (opt-in per category) | Never leaves your computer |
|---|---|
| launcher settings (a whitelist: background, animations, RAM, JVM args, download limits/workers/jobs, log level) | Microsoft / Xbox / Minecraft tokens, refresh tokens, passwords |
| instance metadata: name, Minecraft version, loader, memory, JVM args, created/last played | the cloud token itself (kept in the OS secret store), CurseForge API key |
| profiles: account **name, uuid, type** only (a Microsoft profile appears on a new device as "sign in again") | game/Java/download paths, Azure client id, machine-specific values |
| | mods, worlds and files (only via explicit backups) |
Tests assert that a refresh token, Minecraft token, Java path, Azure id and local paths never appear anywhere in the server's database or storage.

## Architecture
* `suffer_cloud/` – dependency-free **WSGI** app (stdlib + SQLite + scrypt). REST/JSON under `/v1`, `BlobStore` abstraction (local disk provided; implement the
  interface for S3-style storage), per-user quota, rate limiting, security headers, HTTPS enforcement. Runs with the bundled dev server or any WSGI server.
* `suffer/cloud/` – client: `client.py` (HTTPS-only except localhost), `mapping.py` (allow/deny rules, validation of everything received),
  `sync.py` (engine), `backups.py`, `manager.py` (facade used by the UI).

## Sync model and conflicts
Documents (`settings/main`, `instances/<id>`, `profiles/<id>`) carry a server version. Each device remembers the version + content hash it last synced.
* only the cloud changed → applied · only this device changed → pushed · **both changed → conflict**: nothing is overwritten; the Cloud Sync page shows the differing
  fields and you keep this device's or the cloud's version.
* A first-time device whose settings are still the untouched defaults simply adopts the cloud settings; customised settings conflict instead.
* **Deletions never delete local data.** A removal elsewhere is reported; removing locally to follow the cloud deletes only the launcher entry, not files/saves.
* **Offline queue:** pending work is recomputed from local state each sync (including remembered deletions), so edits made offline are sent when the server is reachable.
* Everything received is validated (ids, names, versions, loaders, numeric ranges) and invalid documents are ignored with a notice.
* Switching to a different cloud account resets sync state, so two accounts never mix.

## Backups
Config (`config/`, `options.txt`, `servers.dat`) and chosen worlds → one zip (never mods, logs, accounts). Uploaded content-addressed (SHA-256 verified server and client side),
subject to quota and the per-file limit. Restore downloads, verifies the checksum, extracts to a temp folder with a strict whitelist (no traversal, no symlinks, nothing outside
`config/`, `options.txt`, `servers.dat`, `saves/<world>/`), then swaps it in; replaced files are kept in `cloud-restore-undo-<time>` in the instance.

## REST API (summary)
`GET /v1/health` · `POST /v1/auth/register|login|logout` · `GET|DELETE /v1/account` · `GET /v1/sync/changes?since=` · `POST /v1/sync/push` ·
`PUT|GET|HEAD /v1/blobs/<sha256>` · `POST|GET /v1/backups` · `DELETE /v1/backups/<id>`. Auth: `Authorization: Bearer <token>`. Errors: `{"error": code, "message": text}`.

## Server security
Passwords: scrypt with a per-user salt, constant-time check, work spent for unknown e-mails. Session tokens: random 256-bit, only their SHA-256 is stored, expire (default 30 days),
revocable (logout). Login failures are rate limited per address/e-mail (429 + Retry-After); sign-ups are rate limited. Limits on body sizes, document sizes/depth, doc/backup counts.
Users are isolated at every query. Blob keys are validated hex (no paths). `SUFFER_CLOUD_REQUIRE_HTTPS=1` refuses plain HTTP.

## Known limitations
* **No password reset and no e-mail verification** (no mail server involved). A lost password means the account's data cannot be recovered; the operator can only delete the account.
* "E-mail already registered" is visible at sign-up (account enumeration is possible there; sign-in does not reveal it).
* Rate limiters are in memory per process (use one worker with threads, or limit at the proxy).
* Blob upload/restore of very large worlds is limited by `SUFFER_CLOUD_MAX_BLOB_MB` (default 512 MB); no resumable uploads yet.
* Not yet exercised: multi-machine deployments, S3 storage backend (interface only), and the Qt Cloud Sync page (compiled and import-checked only).

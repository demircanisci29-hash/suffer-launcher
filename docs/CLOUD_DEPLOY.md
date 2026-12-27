# Deploying Suffer Cloud

## 1. Try it locally (development)
    python -m suffer_cloud --port 8787 --data-dir ./cloud-data
In the launcher: *Cloud Sync → Server* → `http://localhost:8787` (plain http is accepted only for localhost) → *Create account*.
The dev server is single-process and has no TLS – never expose it to the internet.

## 2. Production checklist
1. A server (any Linux VM) with Python 3.10+ and a domain name.
2. `python -m venv venv && venv/bin/pip install -r requirements-server.txt` (gunicorn, or waitress on Windows).
3. Copy `deploy/cloud.env.example` to `/etc/suffer-cloud.env`; set at least `SUFFER_CLOUD_DATA_DIR`, quotas, `SUFFER_CLOUD_REQUIRE_HTTPS=1`.
4. Run the app **bound to 127.0.0.1** with `deploy/suffer-cloud.service` (systemd) or `deploy/Dockerfile` + `deploy/docker-compose.yml`:
   `gunicorn -w 1 --threads 8 --timeout 300 -b 127.0.0.1:8787 "suffer_cloud.app:create_app()"`
5. Put a TLS-terminating proxy in front (`deploy/Caddyfile` gets certificates automatically; for nginx use `client_max_body_size 520m;` and pass `X-Forwarded-Proto`).
   Only then set `SUFFER_CLOUD_TRUST_PROXY=1` – the app must not be reachable directly, otherwise clients could spoof `X-Forwarded-*`.
6. Open registration while your users sign up, then set `SUFFER_CLOUD_ALLOW_REGISTRATION=0`.
7. Check `https://your-domain/v1/health` → `{"ok": true, ... "https": true}` and use the launcher's *Test* button.

## 3. Operations
* **Back up** `SUFFER_CLOUD_DATA_DIR` regularly: `sqlite3 cloud.sqlite3 ".backup 'cloud-backup.sqlite3'"` for the database (safe while running) + copy `blobs/`.
* **Upgrade:** replace the `suffer_cloud/` folder and restart (the schema is created idempotently; there are no migrations yet).
* **Remove a user:** the user can delete their own account in the launcher; an operator can delete the user's rows (CASCADE) and the `blobs/<user id>/` folder.
* **Logs:** access lines contain method, path, status and user id only – never tokens, passwords or bodies.
* Config files in `deploy/` are templates that were **not** run in the development environment – review and test them before relying on them.

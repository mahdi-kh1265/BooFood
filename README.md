# BooFood R01 implementation

This repository currently contains a **local development prototype**, not a deployable Cloudflare app. It uses Python 3.10+ standard library, SQLite and a dependency-free mobile web UI. The original reference model is kept as the canonical recommendation core. See [status](docs/STATUS.md) for exact completed gates and blockers.

## Start locally

From the repository root, with Python 3.10+:

```powershell
python backend/cli.py --db backend/boofood.sqlite provision my-household "Person A" "Person B"
python backend/cli.py --db backend/boofood.sqlite import-handoff my-household "C:\private\seed_restaurants.csv"
python backend/cli.py --db backend/boofood.sqlite import-handoff my-household "C:\private\seed_restaurants.csv" --commit
python backend/cli.py --db backend/boofood.sqlite approve-diet my-household RESTAURANT_UUID_AFTER_IMPORT
python backend/server.py
```

Open `http://127.0.0.1:8787`. The first command prints two distinct high-entropy keys once; save them privately. The imported restaurant IDs are deterministic UUIDv5 values from `household + '/boofood/' + source-id`; query the private DB locally to find an ID. The importer does **not** publish the private CSV or create historical visits. It refuses incomplete/unexpected 37-row files. All imported dietary statuses are `unknown` until reviewed and explicitly approved. To use a synthetic catalog instead, use `import` with the columns documented in `backend/cli.py`; preview before `--commit`.

Run checks with `PYTHONPATH=backend python -m unittest discover -s backend/tests -v` (PowerShell: `$env:PYTHONPATH='backend'` before the Python command), and `node --check frontend/public/app.js`. Python runs the schema migration automatically on a new local database. No dependency installation or remote action occurs.

## Current behavior

Two separately provisioned users share one SQLite database. Login creates an HttpOnly SameSite session cookie, unsafe writes require CSRF token, and private reads are scoped to the authenticated household. Tonight rolls the canonical hierarchical Bayesian distribution, persists exact probabilities, enforces known eligibility, and records an explicit shared acceptance. Journal logs real meals, independent stars, bill corrections/deletion and observed totals. Places can be added and edited with manual state, price and dietary review. Offline journal creation queues in IndexedDB with stable IDs and syncs when the app is opened or reconnected. The service worker caches only the public shell; API requests bypass it.

This local server binds only to `127.0.0.1`, uses an HTTP development cookie, and is **not suitable for public exposure**. Do not port-forward it. It lacks production secure cookies, Cloudflare Worker/D1 integration, a full editor, backup/restore, and some conflict workflows. A PWA installation on another phone requires a deployed HTTPS site, which is not present yet. Details in `docs/STATUS.md`.

## Privacy and data

Never add actual household data, the handoff, a database, login keys, or `.env` files to git. `.gitignore` excludes likely private paths. Check `git diff --cached` and `git ls-files` before committing. SQLite is authoritative for this local prototype; back up the private `.sqlite` file to an encrypted user-controlled location before changing schemas. The app stores no payment details. A pending offline journal entry exists only in that browser until synchronized, and browser storage can be cleared by the OS.

## Deployment

**Do not deploy this prototype** as the production app. Python Worker + D1 integration, secure cookie/CSRF/origin handling on HTTPS, migration and provisioning tools, and actual free-tier CPU testing are incomplete. The intended deployment is one same-origin Cloudflare Worker with static assets and a private D1 database on a verified free account. There is no automatic upgrade or billing resource in this repository. See `docs/ADR/0001-local-prototype.md`.

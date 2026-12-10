# BooFood

An installable, mobile-first restaurant recommendation PWA for two private accounts sharing one household. Source code is public; restaurant preferences, journals, credentials and backups remain private.

The application includes Bayesian restaurant rolls and shared decisions, a permanent dining journal with independent ratings, manually maintained menus/prices/hours, statistics, and owner-controlled import/backup/restore. New journal meals queue durably in IndexedDB while offline and synchronize in the foreground under the original account. The service worker caches the public shell and never caches private API responses.

Production uses one same-origin Cloudflare Worker and D1. The TypeScript API port preserves the existing database, SCRAM-SHA-256 credentials, sessions, mutation receipts and backup formats. Python remains the canonical mathematical reference, with deterministic cross-language golden tests. See [STATUS.md](docs/STATUS.md) for the actual commissioning/deployment state and remaining acceptance checks; a written port is not evidence of production CPU acceptance.

## Run and test

Use Python 3.13+ and Node 22.18+:

```sh
python -m pip install scramp==1.5.0
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
python backend/build_browser.py
```

For PowerShell, set `$env:PYTHONPATH='backend'` before running unittest. Follow [RUN_AND_DEPLOY.md](docs/RUN_AND_DEPLOY.md) for local D1, disposable synthetic accounts, and the existing-database production deployment. Do not rerun provisioning on an existing household.

CI tests the HTTP application, Python Worker and TypeScript Worker on isolated local databases, including Chromium offline/account-switch/lost-response scenarios, authentication/security, imports, compatible backups, and correction-driven model replay. [Runtime measurements](docs/RUNTIME_MEASUREMENTS.md) distinguish synthetic production profiling from ordinary application acceptance.

## Cost and privacy

Workers Free and D1 Free are hard deployment constraints. There are no paid restaurant, map or AI APIs, subscriptions, billing upgrades or automatic capacity upgrades. Free-tier CPU/usage acceptance must be measured and documented before release.

Never commit household data, the private handoff, databases, generated deployment configs, passwords, login keys, sessions, tokens or exports. Imports do not fabricate visits or ratings. Dietary status, unknown prices and unknown hours stay explicit; eligibility is a reviewed menu choice, not food-safety certification.

Keep private backups separately from the computer and preserve pending operation IDs during recovery. Device-local pending meals remain vulnerable to deliberate browser-storage clearing or OS eviction. Ratings, edits and catalog changes currently require a connection. Physical phone installation testing is performed by the user.

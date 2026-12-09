# Running and deploying BooFood

The static mobile PWA and canonical Python recommendation model share one same-origin Python Worker backed by D1. There are no external restaurant, map or AI APIs.

## Local development

Use Python 3.13 or newer and Node 22. From the repository root:

```sh
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
node --check frontend/public/app.js
node --check frontend/public/sw.js
python -m pip install uv
cd backend
uv sync
uv run pywrangler d1 migrations apply boofood-local-test --local
uv run pywrangler dev --local-protocol https
```

For disposable synthetic accounts, run the fixture commands in `.github/workflows/ci.yml`. These fixtures are emulator-only. Never load them into a personal journal. The legacy `python backend/server.py` is a localhost development alternative; advanced import and hours endpoints are Worker-only.

## Production, free plan only

Verify Workers **Free** in the Cloudflare dashboard. Never enable a paid upgrade or automatic upgrade. Create a D1 database named `boofood-db` using the free allowance. Keep the real account/database identifiers and API token out of source, issues and logs.

Set `BOOFOOD_FREE_CONFIRMED=yes` and `BOOFOOD_D1_ID` privately, then from `backend`:

```sh
python deploy_config.py
uv run pywrangler d1 migrations apply boofood-db --remote --config wrangler.production.jsonc
uv run pywrangler deploy --config wrangler.production.jsonc
```

The generated `wrangler.production.jsonc` is ignored. The checked-in config deliberately uses an all-zero local binding. Authenticate Wrangler privately; never paste an API token into a command committed to GitHub.

Cloudflare Git builds can use root `backend`, build command `python -m pip install uv && uv sync && python deploy_config.py`, and the two remote commands above joined with `&&` as the deploy command. Set the two BOOFOOD variables privately. Disable preview builds and automatic production builds until production checks are complete. A Cloudflare build token needs Worker deploy and the intended D1 database permission; review its grants before creating it.

Alternatively the manually triggered GitHub deployment workflow accepts no automatic push/PR trigger. It requires successful CI for the exact main commit and private production environment secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `BOOFOOD_D1_ID`. Its explicit free-plan checkbox is mandatory. Missing secrets fail closed. Do not give production secrets to pull-request workflows.

## Two personal accounts and private import

After migrations, run `python backend/provision.py` locally. It writes `.private/accounts.json` containing two independent high-entropy personal keys and `.private/bootstrap.sql` containing hashes only. Existing files are never overwritten. Store keys in a password manager. Apply the bootstrap SQL to the intended empty production D1 once using its private console or authenticated Wrangler `d1 execute --remote --file` command. Do not paste keys into public logs or chat.

Sign in with the owner key. In Settings select the original private handoff CSV, review the summary, and confirm the import. Exactly 37 restaurants are expected. Importing does not invent visits or observed ratings. All dietary eligibility starts unknown and needs manual review in Places. Initial prices use a provisional 30% food-only buffer; review current prices and hours manually.

Download a private JSON backup in Settings. Restore is owner-only, previewed, revision-checked and replaces only the same household's dining data. It preserves authentication. Keep backups private. A downloaded backup is not an automatic off-site backup policy.

## Installation and verification

After the HTTPS deployment passes authentication, tenant isolation and real-runtime free-limit checks, install through Safari Share > Add to Home Screen on iPhone or Chrome > Install app on Android. Real-device installation and Cloudflare CPU measurements remain unverified until recorded in STATUS.md. The service worker caches only the public shell. Offline journal creation syncs in the foreground after reconnection; offline restart and conflict recovery still need fuller testing.

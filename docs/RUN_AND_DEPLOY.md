# Running and deploying BooFood

The unchanged mobile PWA uses a same-origin Worker and shared D1 database. The TypeScript runtime replaces Python request handling; Python remains the canonical mathematical and authentication reference. Check STATUS.md for whether the migration has reached production. No restaurant, map or AI services are called.

## Local development

Use Node 22.18+ and Python 3.13+. From the repository root:

```sh
python -m pip install scramp==1.5.0
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
python backend/build_browser.py
python backend/tests/worker_fixture.py .private/local-test
cd worker-ts
npx --yes wrangler@4.172.1 d1 migrations apply boofood-ts-local-test --local
npx --yes wrangler@4.172.1 d1 execute boofood-ts-local-test --local --file ../.private/local-test/fixture.sql
npx --yes wrangler@4.172.1 dev --local-protocol https
```

On PowerShell, set `$env:PYTHONPATH='backend'` before the unittest command instead of its POSIX prefix. The generated fixture contains disposable synthetic usernames/passwords in `.private/local-test/fixture.json`. Use only the local emulator with that fixture. Never import synthetic data into the personal household. The Python Worker/emulator and localhost server remain available as reference implementations.

CI runs the same HTTP/Chromium and security/import/restore acceptance suites against both Python and TypeScript Workers on local D1, plus the localhost adapter. Only these isolated emulators allow their self-signed test certificates. Production TLS validation is unchanged.

## Production migration, existing database

Verify Workers **Free** in Cloudflare before deployment. Keep the existing `boofood-db`, household, users and credentials. Do not create a replacement database or rerun account bootstrapping. No paid capacity, subscriptions, billing upgrades or automatic upgrades are permitted.

Privately set `BOOFOOD_FREE_CONFIRMED=yes` and `BOOFOOD_D1_ID` to the existing database identifier. Authenticate Wrangler privately. From `worker-ts`:

```sh
python deploy_config.py
npx --yes wrangler@4.172.1 d1 migrations apply boofood-db --remote --config wrangler.production.jsonc
npx --yes wrangler@4.172.1 deploy --config wrangler.production.jsonc
```

The generated production config is ignored and preserves the existing D1 binding. No new schema migration is needed for the runtime change; the migration command is a check against the existing migration ledger. The checked-in config has an all-zero local-only binding. Never commit account identifiers, tokens, generated configs or private exports.

The existing Cloudflare Git-build pipeline can also remain rooted at `backend`, with its current `uv` / `pywrangler` build/deploy commands. Its production config renderer now targets `../worker-ts/index.ts` without Python runtime flags, while the local Python config stays unchanged. CI verifies that the existing commands package the TypeScript bundle. This is the pipeline used for the runtime migration; no browser build-setting change is required.

For an optional direct TypeScript build pipeline, retain repository `mahdi-kh1265/BooFood`, production branch `main`, existing encrypted build variables and the existing scoped build token. Set:

- Root directory: `worker-ts`
- Build command: `python -m pip install scramp==1.5.0 && python deploy_config.py`
- Deploy command: `npx --yes wrangler@4.172.1 d1 migrations apply boofood-db --remote --config wrangler.production.jsonc && npx --yes wrangler@4.172.1 deploy --config wrangler.production.jsonc`
- Keep preview builds disabled and verify the exact deployed Git commit after the build.

The optional GitHub deployment workflow is manually triggered from main, requires successful CI for the exact main commit and its free-plan checkbox, and uses private production environment secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and `BOOFOOD_D1_ID`. Missing secrets fail closed. Never expose production secrets to PR workflows. Existing Cloudflare Git builds can deploy without setting additional GitHub secrets.

Keep the preceding Python Worker version available for rollback. Both runtimes use the same cookie, session hashes, verifier records, CSRF derivation, mutation receipt keys and database. A rollback must preserve the database and pending operation IDs.

## Accounts, private catalog and backup

The two existing personal accounts have independent passwords and share one household. Preserve their credentials. Password stretching remains the browser's SCRAM-SHA-256 exchange with 600,000 iterations. Backup/restore excludes authentication records, sessions and login keys; it must never be used to reset credentials.

The approved seed and enrichment have already been imported. Do not repeat research or import merely to deploy. Future owner imports: select the private CSV or researched JSON in Settings, review the validation summary, and confirm. Seed/enrichment import uses stable identities and preserves existing personal notes and preferences. Unknown prices, hours and dietary status remain explicit. Review an actual non-pork choice before marking a destination eligible.

In Settings, choose **Download private backup**. Keep the downloaded JSON in private storage and copy it to a private location separate from this computer. Restore requires the same household and existing accounts: choose Restore backup JSON, review the preview, and confirm replacement. Version 1 remains supported with a warning that curated metadata is missing; version 2 includes menus, branches, sources and hours. Restore preserves authentication. Export supports up to 5,000 rows per table and 1 MB; larger histories require a private D1 export.

## Offline behavior and installation

The service worker caches only the public application shell. Device-local IndexedDB holds account-scoped drafts, snapshots and durable pending meal operations. Pending meals survive page closure and remain on the device after logout or session expiry. Reconnect and sign in as the original actor to synchronize; another account cannot flush that queue. **Download pending meals** in Settings provides a private recovery copy. Never clear browser storage while entries are pending. Synchronization occurs in the foreground; browser/OS storage eviction cannot be prevented.

Offline queueing currently covers new journal meals. Ratings, edits, deletions and catalog changes require a connection. The journal screen currently shows the latest 50 meals; older records remain in D1 and backups. Actual observations, corrections and deletions drive posterior recomputation.

After HTTPS deployment and production validation, install on iPhone through Safari Share > Add to Home Screen, or on Android through Chrome > Install app. The user will perform physical phone installation testing. Read STATUS.md and RUNTIME_MEASUREMENTS.md for the distinction between emulator tests, synthetic production benchmarks and real application endpoint measurements.


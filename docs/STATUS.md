# BooFood implementation status — R03, 2026-12-09

Source branch: `feat/boofood-r01`. Existing draft PR: https://github.com/mahdi-kh1265/BooFood/pull/1

## Verified evidence

CI run: https://github.com/mahdi-kh1265/BooFood/actions/runs/48294725989
Tested implementation commit: `d0d82d5c835926df36ccc130bc7311b01f4cebbace2207e4237d9c33771a2b94`.

- 19 Python reference and SQLite handler tests passed on GitHub-hosted Ubuntu.
- JavaScript syntax checks passed.
- Dependency audit reported no known vulnerabilities in the test environment.
- Real Chromium acceptance passed against the SQLite HTTP server.
- Both D1 migrations applied to a separate disposable local D1 emulator.
- Python Worker started under pywrangler/workerd.
- The same Chromium acceptance passed against that Worker and local D1 over HTTPS.
- The browser flow verifies two independent account logins, anonymous denial, shared decision acceptance, persisted dinner, independent ratings, refresh, offline journal creation and reconnect sync, catalog creation, mobile width, and no page exceptions.
- All CI fixtures are synthetic. No real preferences, credentials, private import or journal are sent to CI.
- PNG 180/192/512 icons, manifest references and public-only service worker cache are committed. Physical installation has not been tested.

## Cloud account observations

Using the connected Chrome dashboard, Workers **Free** was visibly the current $0 plan. No Workers projects or D1 databases existed initially. Created the empty production D1 database named `boofood-db` and verified its dashboard showed zero tables. No remote schema, accounts, private preferences or journal data have been imported.

No paid plan, billing upgrade, external paid API or domain was enabled. Production account/database identifiers remain outside public configuration. The committed Wrangler configuration points to a placeholder **local test** binding.

Cloudflare GitHub OAuth is now connected and BooFood is selected. The Python build/deploy form is prepared with preview builds disabled and the D1 identifier encrypted. The default build-token permissions require review before creation. No production Worker or deployed app URL is claimed.

## Gate status

| Gate | Status | Evidence / remaining |
|---|---|---|
| G0 | PARTIAL | Reference 15/15 and original 25-table schema passed; existing remote preserved; public source uploaded. Full task-history secret scan remains. |
| G1 | PARTIAL | Real same-origin SQLite and Python Worker/local D1 browser tests pass. Dependency lock/toolchain pinning and complete bootstrap documentation remain. |
| G2 | PARTIAL | Worker has hashed high-entropy credentials/sessions, Secure HttpOnly SameSite cookie, CSRF/origin checks, D1 login-rate buckets and own-session revocation. Broader threat tests and actual production provisioning remain. |
| G3 | PARTIAL | Canonical Bayesian engine, persisted distribution, roll, veto and shared accept exercised through browser. Branches, verified hours, travel, stale acceptance cases and broader property tests remain. |
| G4 | PARTIAL | Actual journal, independent ratings and versioned correction/deletion routes implemented; journal/rating creation verified in browser. Full edit/delete replay and food hall tests remain. |
| G5 | PARTIAL | Offline creation/reconnect and independent-user shared data pass in Chromium. Offline restart, service worker upgrades, auth-expiry/conflict resolution and browser storage failure tests remain. |
| G6 | PARTIAL | Place add/edit/state/price/diet review and basic observed stats implemented. Manual hours editor, branches/vendors/travel and detailed analytics remain. |
| G7 | PARTIAL | Static mobile frontend accepted for this MVP, PNG icons/manifest/SW committed, mobile width checked. HTTPS installation on real phones and Chrome install audit remain. |
| G8 | PARTIAL | Worker uses canonical Python model with grouped SQL inputs. Fairness uses latest 100 paired ratings, with omitted EWMA influence bounded by .9^100; exact all-history replay remains. Predictive pricing/simulation are deferred. |
| G9 | PARTIAL | Synthetic-only CI and dependency audit pass. Full security suite and backup/export/restore are incomplete. |
| G10 | BLOCKED | Account Free plan and empty D1 verified. Browser authorization interrupted; no production Worker, deployment, private import, or actual Worker CPU/latency/usage measurements. |

## Runtime decisions and limits

Python remains canonical and is also used in the Worker; no TypeScript port is required by current local evidence. Real Cloudflare CPU is **not measured**; local/emulator wall time cannot establish Free CPU compatibility.

Worker model inputs use grouped rating counts, last-visit aggregates, category counts and a bounded paired-rating tail, eliminating unbounded history serialization and per-restaurant preference queries. Database row scans and long-history performance still need measurement. The original SQLite development server retains its simpler history replay and must remain localhost-only.

The Worker D1 adapter must pass a retained Python list of statements to the SDK batch method. Manually converting the list with pyodide to_js released borrowed proxies and broke atomic writes; the corrected pattern passes the browser test. Batch guards and receipts are present, but the comprehensive lost-response, cross-household and rollback tests remain necessary.

Manual weekly hours are implemented with split, overnight, Sunday rollover and holiday evaluation; a single primary-location editor is available. Branch management and travel selection remain incomplete. Strict hours excludes unknown schedules. The app does not claim verified availability or dietary certification.

## Current implementation checkpoint

33 Python tests pass locally and in CI. Expanded CI https://github.com/mahdi-kh1265/BooFood/actions/runs/48428580845 passed for ed554478a4f96e7a536ee4241019eeb992176d01ffd8d944e9ee1a34980b7b0f. PR #1 was merged to main as e56c6c1a9e9df723a2637a62c7b4d040de888d7bd449ee9267bb669476a7eee3. The passing run includes JavaScript syntax, dependency audit, Chromium against SQLite HTTP and Python Worker/local D1, and Worker HTTP security/import/restore checks.

Added owner-only 37-row CSV import with deterministic identifiers, no invented visits/observations, and conservative provisional pricing. Added same-household core JSON backup/restore with account preservation, field/parent validation, revision checks and atomic batches. Added manual weekly-hours editor and shared persistent veto context. Added actor-and-route-scoped retry receipts, simultaneous retry and two-user collision tests. Production identifiers remain in ignored private config or encrypted build settings.

The expanded Worker browser check found background refresh could reset a journal draft. Persisting draft form state fixes the observed race. The new Chromium run verifies offline creation/reconnect, independent ratings and no page errors. Worker HTTP checks pass for concurrent identical requests, actor-scoped receipt collisions, CSRF/origin/cookie protection, tenant isolation, stale versions, hard filters, 37-row import with no fabricated observations, backup roundtrip and logout revocation. These remain emulator results, not production runtime measurements.

## Next required action

Complete the prepared Cloudflare deployment from the green implementation now on main. Workers Free was reverified in the dashboard ($0, 100,000 requests/day, 10ms CPU). Browser control disconnected while checking narrower token options; the separate Cloudflare Chrome window is minimized and must be restored/reconnected before continuing. Its default build token grants broad account capabilities, so review scope before creation. Verify real Cloudflare Free CPU/latency and production account isolation before importing real private data. Provisioning source is ready but real personal keys have not been created or uploaded.

The manual deploy workflow now checks exact-main successful CI, a verified-free-plan input and private environment secrets. It does not deploy on push or pull request. It has not yet been exercised with production credentials. See RUN_AND_DEPLOY.md for exact commands.

Remaining gates include full history privacy scanning, production runtime measurement, exact all-history fairness replay, feedback learning, travel/vendor UI, offline restart/auth-expiry/conflict flows, fuller analytics and physical phone installation. Gate rows above describe the last fully verified baseline; the additions in this checkpoint remain under expanded CI validation.

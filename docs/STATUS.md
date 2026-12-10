# BooFood R04 commissioning status

The R03 implementation was merged in PR #1 at e56c6c1a9e9df723a2637a62c7b4d040de888d7bd449ee9267bb669476a7eee3. CI run 48428580845 passed 33 Python tests, JavaScript checks, dependency audit, Chromium against SQLite HTTP and Python Worker/local D1, and Worker security/import/restore tests. Physical phone installation was not tested.

R04 branch: feat/boofood-r04-production. Corrective PR: https://github.com/mahdi-kh1265/BooFood/pull/2.

## Observed production state

R04 PR #2 passed CI 48434541208 (36 tests plus both browser paths and security checks) and merged at 366f95b53acb48601ebac4e04cd8fcad3ef0eaad2b1662ad46dcc3b71093e4dd. Main CI 48435243486 also passed. The manual Cloudflare retry then succeeded, applied migrations 0001 through 0004 and bound DB. The public HTTPS application renders and health confirms the Python Worker with working D1 reads. Chrome exposes its install action.

Real password verification is NOT working in this deployed version: a synthetic invalid-login request returned a caught JavaScript exception / HTTP 503. Live Cloudflare tail measured 22ms CPU and 255ms wall time for that single failed invocation. This is not a percentile, successful authentication, or verified CPU margin. No real accounts or private restaurant data were provisioned.

The runtime correction uses standard SCRAM-SHA-256 with maintained libraries, keeps 600,000 PBKDF2 iterations on the device, and avoids the production runtime KDF cap. It includes replay prevention, fake records, local browser bundling, preview-URL disabling and bundle trimming; it is under validation. See ADR/0002-password-auth.md.

### Initial build history

The user manually triggered the initial Cloudflare build. The dashboard shows it failed during automatic dependency installation: setuptools discovered migrations and node_modules as unintended packages. Building/deploying and migrations were not reached. The existing Worker resource has no DB binding yet. Do not claim a working application URL or populated production data.

A packaging correction explicitly disables package discovery for this tool-only Python project. CI reproduces Cloudflare's automatic wheel build with an extra node_modules directory. This correction is under exact-commit CI validation. No duplicate database or Worker was created.

## R04 implementation under validation

Conventional username/password UI, 600,000-iteration salted PBKDF2-SHA256 verification through native Web Crypto, private administrative provisioning/recovery and session revocation are being tested. Local password tests use standard-library verification; Worker and actual production CPU compatibility are separate release requirements. See ADR/0002-password-auth.md.

The existing implemented features include two private account sessions, canonical Bayesian rolls and persisted distributions, shared decisions/vetoes, independent ratings, versioned journal edits/deletes, foreground offline queue, manual catalog and weekly hours, owner-only 37-row private CSV import and account-preserving core backup/restore. These have R03 emulator evidence; R04 changes require fresh validation.

## Release blockers

- Corrected Cloudflare build and remote migrations/binding.
- Production authentication/authorization and actual CPU measurements.
- Private boo1/boo2 provisioning and secure local password delivery.
- Real restaurant research, structured menu viewing/editing and source coverage.
- Real 37-destination import with no fabricated visits/ratings.
- Offline restart, account-switch and pending-entry recovery tests.
- Production journal concurrency, persistence, backup/recovery and mobile/PWA verification.
- Complete relevant public Git-history privacy scan.

Workers Free was previously verified as the current $0 plan. Reverify before deployment; do not enable paid services or automatic upgrades. Real cloud identifiers, seed preferences, credential files and backups must remain private.

The canonical Python model is preserved. Bounded 100-paired-rating EWMA approximation and deferred travel/vendor optimization remain documented R03 limits. R04 defers advanced research/analytics and physical iPhone testing as instructed.

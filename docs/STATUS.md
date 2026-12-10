# BooFood implementation status

## Verified milestone — R04 authentication

PR #3 merged at ec0a14dd0cb5983546c763838ad4a818049c27c2949b38caad9dc172a77f1e7e.
CI 48440583574 passed 40 unit tests, HTTP/Chromium acceptance against SQLite and Python Worker/local D1, Worker security/import/restore checks, packaging and dependency audits (no known vulnerabilities). These are synthetic tests, not production household validation.

Cloudflare build c3d7406c-348f-4c0d-b204-d6da9e537f5c succeeded; version bb7e3d9c is 100% Ready. Production D1 is bound. Workers Free is still the current $0 plan. No billing upgrade was enabled. Physical phone installation is deferred.

A production check found stale service-worker JavaScript could call the obsolete password endpoint. Content-derived script URLs now bypass the old cache and are included in the new offline shell. This correction requires its own CI and deployment verification.

## Current private-data state

Read-only production counts before account setup: zero households, users, restaurants and visits.
No private preferences or credentials are included in source, test fixtures or CI.
Account generation and provisioning are pending. No successful production user sign-in is claimed.

## Remaining commissioning work

- Production authentication success, rejection, session/CSRF checks and actual CPU measurements.
- Private boo1/boo2 accounts and secure local password delivery.
- Research/import 37 approved restaurants, official source coverage, menus, hours and editing.
- Offline restart, account switching, pending-entry recovery and journal concurrency.
- Production backup/restore, privacy scan and final run/deploy instructions.
- Physical iPhone/Android testing by the user.

The canonical mathematical engine is preserved. The bounded 100-paired-rating EWMA approximation and deferred travel/vendor optimization remain documented limits. No fabricated visits, ratings or dietary certifications may be imported.

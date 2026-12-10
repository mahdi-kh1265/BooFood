# BooFood implementation status

## Verified milestone — R04 authentication

PR #3 merged at ec0a14dd0cb5983546c763838ad4a818049c27c2949b38caad9dc172a77f1e7e.
CI 48440583574 passed 40 unit tests, HTTP/Chromium acceptance against SQLite and Python Worker/local D1, Worker security/import/restore checks, packaging and dependency audits (no known vulnerabilities). These are synthetic tests, not production household validation.

Cloudflare build c3d7406c-348f-4c0d-b204-d6da9e537f5c succeeded; version bb7e3d9c is 100% Ready. Production D1 is bound. Workers Free is still the current $0 plan. No billing upgrade was enabled. Physical phone installation is deferred.

PR #4 merged at 5ef9082215d768d78708745aab5dd97e7fac316e95cc4d269bfc1f0f8a5b1f7f. CI 48443127703 passed 41 unit tests and both browser/security paths. Cloudflare build 22411a75-5037-4d6a-94e8-901c15336096 deployed the content-versioned scripts. A live browser reload confirmed both versioned script URLs and an invalid login completed the SCRAM begin/finish exchange with HTTP 401 and the expected generic error, without a Worker exception. Successful real-user login remains pending account provisioning.

Actual production CPU samples for two synthetic invalid-login exchanges: begin 61ms/388ms wall and 41ms/259ms wall; finish 26ms/137ms wall and 16ms/141ms wall. All invocation outcomes were ok, but CPU is above the Free plan's stated 10ms allowance. This is an unresolved deployment acceptance issue, not verified CPU headroom or a percentile. Do not enable paid capacity. Temporary live logs were paused and closed.

## Current private-data state

Read-only production counts before account setup: zero households, users, restaurants and visits.
No private preferences or credentials are included in source, test fixtures or CI.
Two distinct strong passwords and a hashed bootstrap SQL file were generated in an ignored local folder. The SQL was executed against a fresh local schema and both password/SCRAM exchanges were verified. The user completed production provisioning. A read-only query confirmed boo1/owner and boo2/member both have SCRAM records. Successful live sign-in has not yet been tested. No successful production user sign-in is claimed.

## Remaining commissioning work

- Production authentication success, rejection, session/CSRF checks and actual CPU measurements.
- Private boo1/boo2 accounts and secure local password delivery.
- Research/import 37 approved restaurants, official source coverage, menus, hours and editing.
- Offline restart, account switching, pending-entry recovery and journal concurrency.
- Production backup/restore, privacy scan and final run/deploy instructions.
- Physical iPhone/Android testing by the user.

The canonical mathematical engine is preserved. The bounded 100-paired-rating EWMA approximation and deferred travel/vendor optimization remain documented limits. No fabricated visits, ratings or dietary certifications may be imported.

## Catalog milestone under integration validation

Local 49-test suite passes. Adds sourced profiles, branch metadata and schedule editing, curated menu viewing/editing with dietary notes, owner-only researched-JSON import, known-closure exclusion, cuisine delimiter correction, and backup v2 including all new facts. Legacy v1 restore previews explicitly flag missing metadata. Browser tests now cover mobile menu editing and escaped descriptions; Worker tests cover fact import, stale edits and tenant boundaries. Exact-commit CI and production deployment of this milestone are pending. No real restaurant data is included in the public source.

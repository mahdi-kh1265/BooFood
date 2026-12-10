# BooFood implementation status

## Production deployment

The production request runtime is TypeScript. PR #7 merged at `98d9542931ec9d31df5ebd63b55031da6a77225144e4a1b5b6b48745970e111a`; Cloudflare build `d7fa16f7-d435-4a52-b866-c4a76fb852c7` succeeded and version `b3453767-da5b-4bad-88a5-aaa45dacbd77` was observed 100% Ready. The existing D1 binding, household, credentials and frontend were preserved. No paid plan, billing upgrade or automatic capacity upgrade was enabled.

Exact-head PR CI 48474345113 passed all three jobs. Exact merged-commit CI 48474907604 also passed. The synchronized local checkout passes 60 tests. Python remains the canonical mathematical/reference implementation and its Worker emulator remains tested.

The existing production owner session survived the runtime migration. Live browser checks confirmed the real household journal has zero meals and zero ratings, and statistics show zero observed spending. A shared accepted decision is not a journal observation. No synthetic meals were inserted into the personal household.

## Private catalog and backup

The private seed and researched enrichment were imported through the authenticated owner interface. A downloaded version-2 production backup validated:

- Exactly 37 original destination records, 337 curated menu entries, 37 branches and 25 verified weekly schedules.
- All 28 supplied subjective preference records and original stable identities preserved.
- Zero actual visits and ratings.
- Separate dessert-only eligibility and closure exclusions; replacement branches remain inactive.
- Backup restoration into an isolated local database and repeated enrichment preserve manual data without duplicates.

Two destinations subsequently received documented non-pork choice reviews, preserving original notes. Other unknown dietary states remain explicit. Unverified prices remain null; 12 weekly schedules remain unverified. No food-safety certification is claimed. Refresh the private backup after final owner review; do not commit research, preferences, notes or exports.

## CPU and latency evidence

Differential production profiling identified Python/D1 bridge overhead. With seven sequential D1 SELECTs, Python p95 CPU was 31ms versus TypeScript 6ms. Python had one enforced CPU-limit failure in its combined workload. TypeScript batching measured p95 CPU 1ms for D1 and 2ms with cryptography, maximum 3ms and no failures across 200 requests. These are synthetic benchmarks against a separate empty D1 database.

The actual TypeScript application then completed 700 authenticated read-only production requests, 100 per endpoint, with zero errors:

| Endpoint | Browser latency p95 |
| --- | ---: |
| Account/session | 99.2ms |
| Restaurant list | 103.3ms |
| Journal list | 108.2ms |
| Shared decisions | 102.0ms |
| Statistics | 112.4ms |
| Recommendation preview | 122.9ms |
| Restaurant details | 183.8ms |

The downloaded report confirms `typescript-worker`. Browser timing includes network and scheduling delays and is not CPU. Correlation with Cloudflare invocation CPU logs is still pending after Chrome disconnected. Do not claim the ordinary-endpoint p95 CPU target below 7ms until that correlation is complete. Temporary invocation logging was enabled for this measurement and must be disabled after collecting it. No request/response bodies are included in automatic invocation logs; downloaded telemetry stays private.

First-observed synthetic handler markers are documented separately in [RUNTIME_MEASUREMENTS.md](RUNTIME_MEASUREMENTS.md). They are not guaranteed infrastructure cold starts or cold-start percentiles. Production authentication CPU after the migration remains to be measured.

## Authentication, authorization and journal validation

Automated tests cover 84 mathematical scenarios, 84 complete SCRAM transcript variants, 126 SQL-backed recommendation scenarios across corrections/deletions/hours, full-size synthetic catalog identity/enrichment parity, and version-1/2 backup round trips. Existing verifier records and 600,000-iteration browser KDF are preserved; TypeScript requires native constant-time comparison.

HTTP/Chromium, Python/local-D1 and TypeScript/local-D1 acceptance cover independent synthetic accounts/ratings, tenant and owner authorization, origin and CSRF protections, secure cookies, challenge replay, session expiry/revocation, rate limiting, atomic stale-write rejection and idempotent retries. These synthetic security checks do not substitute for the remaining personal production account checks.

Offline browser acceptance covers draft refresh/restart, page closure/reopening offline, multiple durable pending entries, loss of session cookies, reauthentication, account switching without flushing another actor's queue, reconnection, concurrent flush triggers, committed requests with lost responses, and service-worker upgrade during a simulated API deployment outage. Pending entries survive those cases and retry once. Historical corrections and soft deletions recompute recommendation inputs and posteriors from observations.

## Remaining commissioning gates and explicit limits

- Finish actual production CPU/log correlation and post-migration authentication measurements.
- Verify the partner password and browser account switching, secure access to both existing passwords, production logout/rate-limit/CSRF/authorization checks.
- Complete remaining production menu/hours/roll/veto/shared-decision screens and final private backup.
- Verify a pending entry across an actual production redeployment in an isolated synthetic household; current upgrade/outage evidence is emulated. Never use the actual household for synthetic visits.
- Physical iPhone/Android installation testing is deferred to the user.
- Device/OS storage eviction cannot be prevented; pending-meal export is available. Synchronization is foreground only.
- Queueing covers new meals; ratings, edits, deletions and catalog changes require a connection. The journal screen shows the most recent 50 meals; older records remain in D1/backups. Backup export is bounded to 5,000 rows/table and 1 MB.
- The reference retains the documented bounded 100-paired-rating fairness tail and deferred travel/vendor optimization.

Advanced recommendation research, predictive pricing, discovery and elaborate analytics remain out of scope until commissioning is complete.

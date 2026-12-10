# BooFood implementation status

## Production state

The Python Worker remains the production runtime. No runtime migration, password replacement, paid plan, or billing upgrade has been performed.

PR #6 merged at 16267dfb014d31d5275c71c16b76d398d1e390a8a09731fb6988860492c7f200 after exact-head CI 48450995076 passed all 49 unit tests, HTTP/Chromium and Python Worker/local D1 acceptance, security/import/restore checks, packaging and dependency audits. The updated production owner interface and its existing session were verified in Chrome after deployment.

Both existing personal accounts were provisioned previously. Production owner sign-in and session persistence are verified. Production partner password sign-in, account switching and complete production security acceptance remain unverified. Existing credentials are preserved in the private local account file; do not regenerate them.

## Private catalog and backup

The original private seed and researched enrichment were imported through the authenticated owner interface. A downloaded production version-2 backup was validated locally:

- Exactly 37 original destinations, 337 menu entries, 37 branches and 25 verified weekly schedules.
- All 28 supplied subjective preference records preserved; restaurant identifiers and original notes match the private seed.
- Zero actual visits and zero ratings. An existing shared decision is not a visit.
- Two destinations have reviewed non-pork choices and are eligible; other dietary states remain explicitly unknown until reviewed. Original notes were preserved and review notes appended. A production recommendation roll succeeded.
- The dessert-only destination remains in the separate cake category.
- The destination requiring non-pork choices retains eight individually sourced menu entries requiring ingredient confirmation.
- The closed Minneapolis destinations have temporary/permanent closure flags. Replacement branches are not activated.
- Backup restoration into a local validation database and repeated enrichment preserved restaurants, notes, preferences, menus and schedules without duplicates.

The private backup is saved outside tracked source. Prices without verified source amounts remain unknown; 12 weekly schedules remain unverified. Initial restaurant budget estimates retain the documented provisional 30% buffer. Public menus are not dietary certification. Research and backup data must never be committed.

## Journal reliability

Production includes actor-scoped IndexedDB snapshots and drafts, preservation of the existing queue on database upgrade, serialized foreground queue flushing, duplicate-submit prevention, expired-session reauthentication without queue deletion, and private pending-meal export.

Chromium tests cover unsaved draft refresh/restart, offline page closure/reopening, multiple durable queued entries across a page restart, lost cookies and reauthentication, switching accounts without flushing another actor's queue, reconnection, lost-response retry, independent ratings, concurrent flush triggers, and basic service-worker control. Worker security tests cover operation-id idempotency, stale edits, own ratings, tenant scoping and backup round trips. These are isolated synthetic emulator tests.

Remaining release checks include real production session expiry/rate limiting, service-worker upgrades and redeployment with pending entries, and browser verification of both production accounts. Historical edits/deletions and posterior replay pass synthetic SQL/API integration tests. Never create synthetic meals in the personal household.

## CPU correction and parity work

The reported production authentication CPU samples remain 61, 41, 26 and 16ms. A later production dashboard summary showed 21ms CPU. These do not satisfy the Free-tier allowance or establish p95 headroom.

PR #7 contains isolated Python and TypeScript diagnostic workloads for baseline request handling, SHA/HMAC primitives, seven sequential D1 bridge calls and their combination. They use a separate empty benchmark database. The auth-equivalent workload approximates primitive/bridge counts; it is not full authentication or the production SQL workload.

The production-account benchmark comparison completed on December 9, 2026, using 400 requests per runtime and a separate empty D1 database. Cloudflare invocation logs were correlated by Ray ID with browser timings. Warm p95 CPU was Python 5ms baseline / 4ms crypto / 31ms seven D1 calls / 29ms combined; TypeScript 0ms / 1ms / 6ms / 8ms respectively. One Python combined request failed with an enforced CPU-limit outcome. See [runtime measurements](RUNTIME_MEASUREMENTS.md) for latency, maxima, sample counts and first-observed invocation caveats.

Differential profiling isolates substantial Python/D1 bridge cost: the seven-call Python workload adds approximately 26ms beyond the empty handler, compared with 6ms for TypeScript. Crypto primitives do not explain the overhead. This supports the authorized TypeScript migration. The combined TypeScript baseline still exceeds the ordinary endpoint target, so batching and production endpoint optimization remain necessary. The complete TypeScript API port is written, including journal operations, shared choices, restaurant/profile/menu/branch editing, seed/enrichment imports, and version-1/2 backup compatibility. Python is still serving production while the port is validated.

The TypeScript mathematical core matches the canonical Python core across 84 deterministic scenarios including posterior parameters, fairness, fatigue, hard constraints and sampling. An additional 84 deterministic complete SCRAM transcripts match Scramp, covering valid proofs, bad proofs, nonce/channel-binding mismatches, fake records and credential-version changes. The existing browser protocol, 600,000-iteration client KDF and verifier format are preserved; native constant-time comparison is required. These ports are not yet serving production.

Local validation now passes 59 tests, including complete synthetic API/SQLite checks, a full-size 37-destination/337-menu import with repeat preservation, 126 SQL-backed recommendation scenarios spanning edits/deletions/hours, and legacy journal receipt hash parity. Exact-head CI 48469347633 passed for measured milestone b5047377233370a487d0525be56bb1fe1e8348a5722275cc59a26daa95004e13. CI 48472667128 passed all three jobs for 97567cfe8ac0298e58d8197b7982b8bc629677d4bee4e039c5af8dc766d9b8a8, including the dedicated TypeScript/local-D1 browser/security/import/restore suite and expanded offline scenarios. The final catalog identity/legacy-backup checks and updated deployment instructions require one final exact-head CI run. The already-merged offline changes are carried forward from production main.

Release acceptance remains incomplete until measured ordinary-endpoint p95 CPU is below 7ms, authentication and journal/security acceptance are complete, and production browser checks pass. Physical iPhone/Android installation is deferred to the user. Advanced recommendation research, predictive pricing, discovery and elaborate analytics remain out of scope.

The batched TypeScript follow-up measured p95 CPU 1ms for D1 and 2ms for D1 plus crypto, maximum 3ms, zero errors in 200 requests. See the measurement report for wall/client latency and first-observed caveats. This is synthetic headroom, not yet a claim about ordinary production endpoints.


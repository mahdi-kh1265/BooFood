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
- All restaurant dietary states remain explicitly unknown until reviewed.
- Café Latte is in the separate cake category.
- Due retains eight individually sourced menu choices requiring ingredient confirmation.
- The closed Minneapolis destinations have temporary/permanent closure flags. Replacement branches are not activated.
- Backup restoration into a local validation database and repeated enrichment preserved restaurants, notes, preferences, menus and schedules without duplicates.

The private backup is saved outside tracked source. Prices without verified source amounts remain unknown; 12 weekly schedules remain unverified. Initial restaurant budget estimates retain the documented provisional 30% buffer. Public menus are not dietary certification. Research and backup data must never be committed.

## Journal reliability

Production includes actor-scoped IndexedDB snapshots and drafts, preservation of the existing queue on database upgrade, serialized foreground queue flushing, duplicate-submit prevention, expired-session reauthentication without queue deletion, and private pending-meal export.

Chromium tests cover unsaved draft refresh/restart, offline page closure/reopening, durable queued entry restart, reconnection, independent ratings, concurrent flush triggers, and basic service-worker control. Worker security tests cover operation-id idempotency, stale edits, own ratings, tenant scoping and backup round trips. These are isolated synthetic emulator tests.

Remaining release checks include multiple pending entries across account switches, explicit lost-response injection, real production session expiry/rate limiting, full historical edit/delete/posterior replay, service-worker upgrades and redeployment with pending entries, and browser verification of both production accounts. Never create synthetic meals in the personal household.

## CPU correction and parity work

The reported production authentication CPU samples remain 61, 41, 26 and 16ms. A later production dashboard summary showed 21ms CPU. These do not satisfy the Free-tier allowance or establish p95 headroom.

PR #7 contains isolated Python and TypeScript diagnostic workloads for baseline request handling, SHA/HMAC primitives, seven sequential D1 bridge calls and their combination. They use a separate empty benchmark database. The auth-equivalent workload approximates primitive/bridge counts; it is not full authentication or the production SQL workload.

The initial Hello World JavaScript baseline dashboard showed 409 microseconds across two preview invocations. This is a preliminary diagnostic signal only, with no cold/warm separation or p95 claim.

The minimal TypeScript benchmark cloud build reported Ready. Its live response, traffic activation, complete sample collection and Python counterpart deployment remain unverified after browser interruption. No measured migration decision is claimed.

A TypeScript mathematical core matches the canonical Python core across 84 deterministic synthetic scenarios, posterior parameters/means/variances, fairness, fatigue, constraints, category/exploration mass, and fixed random draws. Local tests passed 50 unit tests; exact-head CI 48452645289 passed at b5cc729d5aaf4c5705ce9b7a7209fa7ae13493832289beef13891b445f2796c6. Production still uses Python. Preserve golden-vector checks before replacing the engine.

## Current interruption

Browser verification was interrupted before the benchmark response returned. The local command environment subsequently rejected process creation because its Windows sandbox configuration contains an invalid file:///workspace path. GitHub remains accessible. Resume from the existing files and PRs; do not redo catalog research or imports.

Release acceptance remains incomplete until measured ordinary-endpoint p95 CPU is below 7ms, authentication and journal/security acceptance are complete, and production browser checks pass. Physical iPhone/Android installation is deferred to the user. Advanced recommendation research, predictive pricing, discovery and elaborate analytics remain out of scope.

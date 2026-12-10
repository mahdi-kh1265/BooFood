# Workers Free runtime investigation

Measured December 9, 2026 (America/Chicago), source commit `1beb711a9320f365a621c2c1a6335ec544dda361e0bcaa0e9241420b877fd231`. Both diagnostic Workers run on the unchanged Free plan against a separate empty synthetic D1 database. No household records or credentials are used. This is differential profiling, not a sampled stack/flame profile.

The browser performs sequential requests with a 100ms pause. Four workloads each have 100 attempted samples: empty JSON handler, nonce/SHA-256/four HMAC operations, seven awaited D1 SELECTs, and the combined workload. The combined workload approximates primitive and bridge counts; it does not implement a complete SCRAM exchange or production SQL.

| Runtime/workload | Successful warm samples | CPU p95 | CPU max | Worker wall p95 | Browser latency p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| TypeScript baseline | 99 | 0ms | 1ms | 1ms | 49.4ms |
| TypeScript crypto | 100 | 1ms | 4ms | 1ms | 36.5ms |
| TypeScript seven D1 calls | 100 | 6ms | 9ms | 223ms | 243.3ms |
| TypeScript combined | 100 | 8ms | 13ms | 231ms | 252.7ms |
| Python baseline | 99 | 5ms | 5ms | 6ms | 38.9ms |
| Python crypto | 100 | 4ms | 8ms | 5ms | 30.9ms |
| Python seven D1 calls | 100 | 31ms | 55ms | 253ms | 284.0ms |
| Python combined | 99 | 29ms | 34ms | 233ms | 272.6ms |

Cloudflare `cpuTimeMs` and `wallTimeMs` fields are correlated with browser responses by Ray ID. CPU is recorded in integer milliseconds. All 400 TypeScript responses matched invocation records. Python matched all 399 successful responses. The remaining non-JSON failure had a separate `exceededCpu` invocation (CPU 10ms, wall 72ms) and its CPU-limit exception log. Those two records represent one failed request. Failed requests are reported separately from successful-latency percentiles. No TypeScript errors occurred. The combined TypeScript maximum still exceeds 10ms, so this does not establish reliable production acceptance.

First-observed module-state markers: TypeScript baseline CPU 0ms / wall 1ms / browser 80.5ms; Python baseline after an isolate restart CPU 10ms / wall 10ms / browser 472.5ms. These mark the first fetch seen by module state, not a guaranteed infrastructure cold start. Browser timing can include connection setup. One observation cannot establish cold-start p95. An earlier Python latency-only run lacked invocation logging and is excluded from CPU statistics.

Differential result: Python request handling costs approximately 4–5ms; seven D1 bridge crossings increase p95 by approximately 26ms. Native TypeScript calls add about 6ms. Cryptographic primitives do not explain the difference. Python runtime/bridge overhead is the principal measured cause; repeated D1 calls contribute most of the additional CPU and wall time. These controlled differences are not exact additive per-call timings. Existing production authentication samples of 61/41/26/16ms CPU are separate evidence.

Next: batch independent queries, port the API while preserving the database and credentials, verify SCRAM and mathematical parity, then measure real authentication and ordinary endpoints. Target ordinary interactive p95 CPU below 7ms without CPU-limit errors. No paid capacity.

Primary documentation: [limits](https://developers.cloudflare.com/workers/platform/limits/), [production profiling](https://developers.cloudflare.com/workers/observability/profiling-in-production/), [native constant-time comparison](https://developers.cloudflare.com/workers/runtime-apis/web-crypto/).

## Batched TypeScript follow-up

Source commit `b5047377233370a487d0525be56bb1fe1e8348a5722275cc59a26daa95004e13`; 100 requests per endpoint, seven SELECT statements sent through one D1 batch. All 200 responses matched invocation records; zero errors.

| Workload | Successful warm samples | CPU p95 / max | Worker wall p95 | Browser latency p95 |
| --- | ---: | ---: | ---: | ---: |
| Batched D1 | 99 | 1ms / 2ms | 34ms | 275.1ms |
| Batched D1 plus crypto | 100 | 2ms / 3ms | 34ms | 245.2ms |

The first observed batched D1 invocation used 2ms CPU / 76ms wall / 133.6ms browser time. Browser latency did not show the same improvement as Worker wall time in this run; connection/network/browser effects remain in that measurement. This demonstrates synthetic CPU headroom, not production API acceptance. The new API port batches independent queries, but must pass its real D1/browser/security tests and production measurements before rollout.

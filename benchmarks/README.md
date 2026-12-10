# Runtime comparison

These isolated Workers return only synthetic values and use a separate empty D1 database. Never bind them to the household database. Neither accepts passwords nor creates sessions. They are diagnostic workloads, not an alternative authentication protocol.

Four request paths separate URL/JSON handling (`/`), SHA-256 and four HMAC operations (`/crypto`), seven sequential D1 round trips (`/d1`), and their combination (`/auth-equivalent`). The latter approximates server-side SCRAM primitive and bridge counts; it does not replace full authentication acceptance and does not simulate the client-side password KDF or production SQL costs. Python keeps the existing hashlib/hmac implementation, while TypeScript uses native Web Crypto. Each response identifies the isolate and whether this is its first observed invocation.

Use actual invocation CPU/wall fields from Cloudflare, not JavaScript timers, for the comparison. Record at least 100 warm samples per endpoint and identify first-observed samples separately. The `cold` flag is a first-handler proxy, not proof of infrastructure cold start; dashboard preview traffic must not contaminate release evidence. Production p95 acceptance additionally requires real authenticated application endpoints and representative synthetic history.

The generated `wrangler.bench.jsonc` contains a private database identifier and must remain ignored. Free-plan deployment commands are `python ../render.py . && npx wrangler@4.172.1 deploy --config wrangler.bench.jsonc` for TypeScript, and `python ../render.py . && uv run pywrangler deploy --config wrangler.bench.jsonc` for Python. Supply `BOOFOOD_BENCH_D1_ID` privately. No paid services are used.

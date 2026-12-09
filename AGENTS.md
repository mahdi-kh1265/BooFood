# BooFood repository instructions

BooFood is a zero-cost, two-user private dining recommendation PWA. Source code may be public; household data must remain private.

- Use synthetic fixtures only in tracked files, screenshots, CI and public documentation. Never commit personal preferences, actual household seed, notes, login keys, sessions, database exports, `.env` files, cloud account identifiers or local databases. Do not paste secrets into logs. Keep private imports outside the repo or ignored, and check staged changes before pushing.
- No paid APIs, paid plans, billing changes, or automatic upgrades. Manual catalog, price, hours and travel estimates only. Remote deployments require explicit authorization and verified free-plan compatibility.
- Preserve existing work and branch protections; no force push or history rewriting. Commit tested changes on a feature branch.
- Keep mathematical engine pure and deterministic except injected sampling RNG. Raw observations authoritative; model snapshots rebuildable. Missing data is missing, not negative. Enforce hard eligibility rules and keep cake/special separate. Never invent observations or claim dietary certification.
- Every private endpoint must authenticate and authorize both household and actor; validate parent IDs, use prepared SQL, atomic version checks and idempotent writes. Use separate user ratings, no silent overwrites. Private API never cached by service worker. Offline pending writes visible and scoped by user.
- Run relevant tests and build before declaring done. Separate local/emulated evidence from production and physical-device checks. Update docs/STATUS.md with blockers, results, and next steps; no fake success claims or incomplete features labeled finished.

# BooFood implementation status — 2026-12-09

Branch: `feat/boofood-r01`. The tested local prototype is uploaded to the public `mahdi-kh1265/BooFood` repository via the GitHub connection, based on the existing main branch and preserving its license and ignore rules. Draft PR: https://github.com/mahdi-kh1265/BooFood/pull/1 . Initial remote implementation commit: `38037f2b2c1f9cb61ab8801b78bd4e70fb2a87ab52526f766b38aff0189eac9c`. Shell DNS remains blocked, but GitHub connector access is now working. No Cloudflare deployment or phone test is claimed. Private handoff remains outside the repo.

| Gate | Status | Evidence and remaining work |
|---|---|---|
| G0 | PARTIAL | Reference 15/15 passed; SQLite schema loaded and 25 tables verified in tests. Remote identified via connected GitHub repository listing, but shell clone failed. Official free limits reviewed. |
| G1 | PARTIAL | Local standard-library server and static UI implemented; no real HTTP/browser run due loopback restriction. No D1 emulator/Worker. |
| G2 | PARTIAL | Two synthetic key accounts, hashed key/session, logout, CSRF, household scope tested in-process. No production HTTPS cookie, rate limit, or D1 auth. Private 37-row import preview/idempotent commit available locally. |
| G3 | PARTIAL | Pure reference model, persisted roll, exact distribution, veto in UI, accept with decision version. Missing branch selection, verified hours calculation, full uncertainty confirmation and broader property tests. |
| G4 | PARTIAL | Real visits, separate ratings, posterior rebuilt on next roll, home/dessert excluded from dinner counts; versioned visit correction/soft delete implemented. Food hall items and rating deletion absent. |
| G5 | PARTIAL | Shared DB decision and independently rated visits, stable offline journal IDs, foreground sync and conflict on stale rating/version. Lost response retry for visits and rolls tested. Offline browser/device tests absent. |
| G6 | PARTIAL | Places add/edit including state, price, tried and diet review; basic observed stats. Branches, hours, travel, vendors and detailed stats absent. |
| G7 | PARTIAL | Responsive static shell, manifest, SVG icon and SW; HTTPS device install and PNG icon validation absent. React/Vite stack unavailable in sandbox. |
| G8 | PARTIAL | Fairness, category smoothing, fatigue, acceptance factor and Dirichlet math inherited/adapted; predictive cost quantiles and simulation absent. |
| G9 | PARTIAL | Synthetic tests, public-safe source, scoped reads and writes. Export/import backup, full threat test and secret scan not complete. |
| G10 | NOT RUN | No verified free Cloudflare account, D1 binding or Worker CPU measurements. |

Tests executed locally: `PYTHONPATH=backend python -m unittest discover -s backend/tests -v`: **19/19 passed** after replacing network-bound HTTP checks with in-process handler dispatch (Windows sandbox denies loopback client socket). Private importer preview + twice-commit local check: 37 restaurants, zero visits. `node --check frontend/public/app.js` and `node --check frontend/public/sw.js`: passed. `npm view react version`, `git clone`, `git push`: failed DNS; connected GitHub create-file returned 403. No actual server startup or browser UI smoke test has passed yet.

The model currently reads bounded catalog but scans all dinner history per roll in local SQLite; that violates the intended long-history performance gate. Hours are treated as unknown. The UI can only approve dietary choices via the local CLI. This code must not be deployed publicly.

Next actions: obtain networked checkout/dependencies, implement React/Vite frontend and Python Worker/D1 adapter, complete CRUD and journal corrections, test with D1 emulator and real browsers, verify free account, deploy manually after review, measure actual CPU. The current local prototype is suitable for continued development, not production use.

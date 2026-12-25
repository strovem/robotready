# Current project state

Unified v0.5 Core (`integration/v0.5-unified-core` -> `main`). See the chronological entries below and `docs/ROADMAP.md`. Local CPU models remain optional. No cloud deployment, field validation or manufacturer verification.

## Historical M7 snapshot

- Project: RobotReady
- Baseline: v0.3 M7 planning, Pareto trade-off, and export extensions implemented
- Status: M0–M7 complete, verified, and pushed to `github.com/strovem/robotready`.
- Scope: technical prototype + calibration/adapter/persistence + what-if/Pareto/export engineering core; field campaign and commercial launch deferred.
- Current milestone: M7 complete
- Next action: Field survey calibration, UI integration of M7 endpoints, or commercial vision checkpoint swap when explicitly requested by user.
- Decisions: modular Python monolith (`robotready`) with Pydantic v2, NetworkX, FastAPI, SegFormer-B0 ONNX (CPU), ODbL-1.0 OSM micro-importer, TypeScript local SVG dashboard (`web/dist`), ground-truth calibration & ±20% weight sensitivity evaluator, terrain/connectivity adapters, SQLite dataset + route audit persistence, what-if remediation planner, K-shortest Pareto route & readiness matrix analyzer, and WGS84 GeoJSON/Markdown audit exporters.
- Tests executed: backend `pytest -v` (`81 passed in 4.00s`), frontend `npm run typecheck && npm test` (`3 passed`), CLI `python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A` (`exit 0`).
- Model weights installed: `Xenova/segformer-b0-finetuned-ade-512-512` quantized ONNX (`4.4 MB`, rev `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`, upstream `nvidia/segformer-b0-finetuned-ade-512-512` non-commercial research license) in gitignored `models/weights/segformer_b0_ade20k/`.
- Real data imported: `osm_sultanahmet_pedestrian_v1` (28 nodes, 22 ways, ODbL-1.0) + local `geojson_sample_micro_v1` (CC0-1.0) + 5 authorized vision evaluation samples (`data/manifests/vision_manifest.json`).
- Known limitations: SegFormer weights are non-commercial research licensed; vision evaluation is qualitative only (no precision/recall); monocular imagery yields null metric dimensions; demo profiles/weights and what-if interventions are hypothetical/simulated; no field validation.

## Session log
Append dated entries with milestone, files changed, commands executed, outcomes, blockers, and the next ticket.

### 2026-12-16 — Milestone M0 (Foundation)
- **Milestone:** M0 — Foundation
- **Files created/updated:**
  - Root/config: `.gitignore`, `.env.example`, `README.md`, `TASKS.md`, `PROJECT_STATE.md` (starter kit extracted from `RobotReady_Starter_Kit_(1).zip` into `/home/antigravity`)
  - Backend package: `backend/pyproject.toml`, `backend/requirements.lock.txt`, `backend/robotready/__init__.py`, `backend/robotready/models.py`, `backend/robotready/core/__init__.py`, `backend/robotready/core/profiles.py`, `backend/robotready/core/score.py` (M1 placeholder), `backend/robotready/core/route.py` (M1 placeholder), `backend/robotready/providers/__init__.py`, `backend/robotready/providers/geo/__init__.py`, `backend/robotready/providers/geo/synthetic.py`, `backend/robotready/providers/vision/__init__.py`, `backend/robotready/api/__init__.py`
  - Fixtures & docs: `data/synthetic/synthetic_pedestrian_network.json`, `data/manifests/data_manifest.json`, `docs/decisions/0001-m0-foundation-and-data-contract.md`, `docs/evaluation/README.md`
  - Tests: `backend/tests/test_models.py`, `backend/tests/test_profiles.py`, `backend/tests/test_synthetic_fixture.py`
- **Commands executed & outcomes:**
  - `pip install "pytest==9.2.0" "networkx==3.7"` -> installed `pytest==9.2.0`, `networkx==3.7`
  - `pip install setuptools && pip install --no-build-isolation --no-deps -e /home/antigravity/backend` -> installed `robotready==0.1.0` in editable mode
  - `pytest -v` (in `/home/antigravity/backend`) -> `15 passed in 0.49s`
  - `python3 -c "from robotready.providers.geo.synthetic import load_synthetic_dataset; ..."` (in `/home/antigravity`) -> `synthetic_urban_grid_v0_1 11 ['narrow_robot_v1', 'wider_robot_v1']`
- **Blockers:** None for M0.
- **Next ticket:** M1 — Deterministic core (`score.py`, `route.py`, offline CLI demo, edge-case tests).

### 2026-12-16 — Milestone M1 (Deterministic Core)
- **Milestone:** M1 — Deterministic core
- **Files created/updated:**
  - Core logic & CLI: `backend/robotready/core/score.py`, `backend/robotready/core/route.py`, `backend/robotready/cli.py`, `backend/robotready/__main__.py`
  - Tests: `backend/tests/test_score.py`, `backend/tests/test_route.py`
  - Docs & state: `README.md`, `TASKS.md`, `PROJECT_STATE.md`
- **Commands executed & outcomes:**
  - `pytest -v` (in `/home/antigravity/backend`) -> `31 passed in 0.45s`
  - `python3 -m robotready.cli` (in `/home/antigravity/backend`) -> exit 0; showed `narrow_robot_v1` taking `['S01', 'S02', 'S05']` (`454.0 m`) vs `wider_robot_v1` rerouting via `['S01', 'S02', 'S07', 'S08']` (`532.0 m`), `N_HUB -> N_BYPASS_1` found vs `no_path`, and `no_path` on `N_ISOLATED_1` and `N_ISLAND_2`.
  - `python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A --format json` (in `/home/antigravity`) -> valid JSON output with `is_synthetic=true`.
- **Blockers:** None for M1.
- **Next ticket:** M2 — API and Geo data (FastAPI endpoints + permitted GeoJSON/OSM importer).

### 2026-12-16 — Milestone M2 (API and Geo Data)
- **Milestone:** M2 — API and Geo data
- **Files created/updated:**
  - Geo & API: `backend/robotready/providers/geo/geometry.py`, `backend/robotready/providers/geo/geojson_importer.py`, `backend/robotready/providers/geo/osm_importer.py`, `backend/robotready/api/app.py`, `backend/pyproject.toml`, `backend/requirements.lock.txt`
  - Data & manifests: `data/geo_samples/sample_pedestrian_micro_network.geojson`, `data/osm/sultanahmet_micro_osm.json`, `data/osm/sultanahmet_pedestrian_dataset.json`, `data/manifests/data_manifest.json`
  - Tests & state: `backend/tests/test_geo_import.py`, `backend/tests/test_api.py`, `backend/tests/test_synthetic_fixture.py`, `TASKS.md`, `PROJECT_STATE.md`
- **Commands executed & outcomes:**
  - `pip install "httpx==0.29.0"` -> installed `httpx==0.29.0`
  - `fetch_and_store_sultanahmet_micro_osm()` -> fetched 28 nodes and 22 OSM ways (`ODbL-1.0`)
  - `pytest -v` (in `/home/antigravity/backend`) -> `41 passed in 1.05s`
- **Blockers:** None for M2.
- **Next ticket:** M3 — Vision pipeline.

### 2026-12-16 — Milestone M3 (Vision Pipeline)
- **Milestone:** M3 — Vision pipeline
- **Files created/updated:**
  - Vision & API: `backend/robotready/providers/vision/base.py`, `backend/robotready/providers/vision/mock_provider.py`, `backend/robotready/providers/vision/segformer_onnx.py`, `backend/robotready/providers/vision/setup_model.py`, `backend/robotready/api/app.py`, `backend/pyproject.toml`, `backend/requirements.lock.txt`, `.gitignore`
  - Manifests & docs: `data/manifests/vision_manifest.json`, `docs/evaluation/m3_vision_evaluation.json`, `docs/decisions/0002-m3-vision-model-and-license-review.md`
  - Tests & state: `backend/tests/test_vision.py`, `TASKS.md`, `PROJECT_STATE.md`
- **Commands executed & outcomes:**
  - `pip install "numpy==2.5.5" "onnxruntime==1.32.0"` -> CPU ONNXRuntime installed
  - `python3 -m robotready.providers.vision.setup_model` -> downloaded `Xenova/segformer-b0-finetuned-ade-512-512` (4.4 MB, rev `d3e5499f`) and 5 authorized images; ran real CPU inference (211–748 ms/image); metric fields remained `null`
  - `pytest -v` (in `/home/antigravity/backend`) -> `47 passed in 3.16s`
- **Blockers:** None for M3 (non-commercial weight license documented for future commercial swap).
- **Next ticket:** M4 — Local dashboard.

### 2026-12-16 — Milestone M4 (Local Dashboard)
- **Milestone:** M4 — Local dashboard
- **Files created/updated:**
  - Frontend: `web/package.json`, `web/tsconfig.json`, `web/vite.config.ts`, `web/scripts/build.mjs`, `web/index.html`, `web/src/types.ts`, `web/src/api.ts`, `web/src/graph_renderer.ts`, `web/src/main.ts`, `web/src/styles.css`, `web/tests/contract.test.mjs`
  - Backend & tests: `backend/robotready/api/app.py`, `backend/tests/test_dashboard_serving.py`, `TASKS.md`, `PROJECT_STATE.md`, `DECISIONS.md`, `ERRORS.md`
- **Commands executed & outcomes:**
  - `npm install` (in `/home/antigravity/web`) -> installed 14 packages (`typescript 5.9.3`)
  - `npm run typecheck && npm run build && npm test` (in `/home/antigravity/web`) -> `tsc --noEmit` 0 errors, built `web/dist`, `3 passed, 0 failed`
  - `pytest -v` (in `/home/antigravity/backend`) -> `49 passed in 3.35s`
- **Blockers:** `esbuild` npm postinstall script was blocked by host npm `allowScripts` policy; resolved cleanly via pure `tsc` (`NodeNext` ESM) + `scripts/build.mjs` (recorded in `DECISIONS.md` and `ERRORS.md`).
- **Next ticket:** M5 — QA, reproducibility and release.

### 2026-12-16 — Milestone M5 (QA, Reproducibility and Release)
- **Milestone:** M5 — QA, reproducibility and release
- **Files created/updated:**
  - Docs & state: `README.md`, `docs/evaluation/README.md`, `TASKS.md`, `PROJECT_STATE.md`
- **Commands executed & outcomes:**
  - `pytest -v` (in `/home/antigravity/backend`) -> `49 passed in 3.35s` (final verification re-run recorded below)
  - `npm run typecheck && npm run build && npm test` (in `/home/antigravity/web`) -> `tsc --noEmit` 0 errors, `3 passed, 0 failed`
  - `python3 -m robotready.cli` (in `/home/antigravity/backend`) -> exit 0
  - Live Uvicorn HTTP smoke test on `127.0.0.1:8765` -> verified `/`, `/health`, `/v1/profiles`, `/v1/datasets`, `/v1/segments/S01/assessment`, `POST /v1/routes`, `/v1/vision/status`
- **Blockers:** None (known limitations and non-commercial SegFormer license explicitly disclosed).
- **Next ticket:** Post-MVP backlog only upon explicit user request.

### 2026-12-16 — GitHub Push & Milestone M6 (Post-MVP Engineering Core)
- **Milestone:** GitHub repository push + M6 (Calibration, Terrain/Network Adapters & SQLite Store)
- **Files created/updated:**
  - Core & Adapters: `backend/robotready/core/calibration.py`, `backend/robotready/providers/terrain.py`, `backend/robotready/providers/network.py`, `backend/robotready/providers/storage/__init__.py`, `backend/robotready/providers/storage/sqlite_store.py`, `backend/robotready/api/app.py`
  - Tests & Docs: `backend/tests/test_m6_extensions.py`, `.gitignore`, `TASKS.md`, `PROJECT_STATE.md`, `DECISIONS.md`, `README.md`
- **Commands executed & outcomes:**
  - `create_github_repository` + `git push -u origin main` -> created and pushed `https://github.com/strovem/robotready`
  - `pytest -v` (in `/home/antigravity/backend`) -> `53 passed in 4.50s`
- **Blockers:** None.
- **Next ticket:** Field calibration with user-authorized survey data or commercial vision checkpoint upgrade.

### 2026-12-17 — Milestone M7 (What-If Remediation, Pareto Alternatives, Readiness Matrix & Exporters)
- **Milestone:** M7 — Planning, Trade-Off & Export Extensions
- **Files created/updated:**
  - Core & Geo Exporters: `backend/robotready/core/whatif.py`, `backend/robotready/core/pareto.py`, `backend/robotready/providers/geo/exporter.py`
  - API & Config: `backend/robotready/api/app.py`, `.gitignore`
  - Tests & Docs: `backend/tests/test_whatif.py`, `backend/tests/test_pareto.py`, `backend/tests/test_exporter.py`, `backend/tests/test_m7_api.py`, `TASKS.md`, `PROJECT_STATE.md`, `DECISIONS.md`, `README.md`
- **Commands executed & outcomes:**
  - `pytest -v` (in `/home/antigravity/backend`) -> `81 passed in 4.00s` (verified again before final commit/push)
  - `npm run typecheck && npm test` (in `/home/antigravity/web`) -> `tsc --noEmit` 0 errors, `3 passed, 0 failed`
  - `python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A` (in `/home/antigravity/backend`) -> exit 0 (`['S01', 'S02', 'S05']`, `454.0 m`, cost `607.37`)
- **Blockers:** None.
- **Next ticket:** Optional dashboard UI panels for M7 what-if/Pareto/exports, field survey calibration, or commercial vision weight replacement.

- **2026-12-17 · docs: audit M7 baseline and sequence research milestones** 190a9c8 baseline 79 passed, 2 failed. Web 3 passed.

- **2026-12-17 · fix: verify SegFormer assets and report CPU readiness without mock fallback** setup_model --fixtures, pytest 82 passed and web 3 passed with build.

- **2026-12-17 · feat: add relative depth, semantic overlays and labeled CPU benchmark** 84 backend and 3 web tests passed. Both ONNX providers ran on CPU.

- **2026-12-17 · feat: reconcile segment evidence with conservative intervals and policy review** 10 review and score tests passed via pytest.

- **2026-12-17 · feat: index WGS84 segment envelopes and bound area assessments** 17 API, geo, review and M6 tests passed.

- **2026-12-17 · fix: preserve parallel corridors and expose bottlenecks and energy scenarios** 30 route, Pareto, what-if and M7 API tests passed.

- **2026-12-17 · feat: edit bounded hypothetical robot profiles across routing and assessments** 17 backend tests and three web tests passed. Build succeeded.

- **2026-12-17 · feat: connect Studio comparison, sensitivity, simulation and report controls** Build, 3 web tests and Chromium browser.py passed including both models, mobile overflow, editor, exports and no-path.

- **2026-12-17 · test: separate offline and research CI and measure a 10000-edge graph** REAL_VISION=1 pytest 89 passed. Clean archive 87 passed, 2 optional tests skipped. Synthetic route 527 ms.

- **2026-12-17 · build: ship a bounded read-only demo and reproducible local research setup** 90 backend and 3 web tests passed. Non-root read-only Docker served health, status and Studio HTTP 200. CLI 454 m.

- **2026-12-17 · fix: retain explicit zero measurements and reject ambiguous direction flags** Seven GeoJSON and OSM tests passed.

- **2026-12-17 · feat: apply user-associated vision cautions to temporary evidence-aware routes** 93 backend, 3 frontend and full Chromium flows passed with both models and route review.

- **2026-12-17 · feat: add keyboard map navigation and attributed GeoJSON import to Studio** Web typecheck, build, 3 contract tests and Chromium flows including import and zoom passed.

- **2026-12-17 · docs: record clean checkout, CPU, browser and container verification** Code 1a71e92 verified. 93 with models, 91 plus two skipped offline. Both Chromium flows passed.

- **2026-12-17 · feat: benchmark a real Monaco pedestrian extract and preserve OSM junctions** Geofabrik Monaco 8106 nodes and 8500 segments. 23 backend and 3 frontend tests passed. SQLite area returned 20 rows with truncation.

- **2026-12-17 · feat: add independent Apache-2.0 YOLOS detector and fixed-camera motion review** 96 backend and 3 web tests passed. Chromium tested SegFormer, Depth Anything and YOLOS. Detector smoke recorded in ADR 0003.

- **2026-12-17 · fix: isolate research weights and report per-provider readiness** 97 backend tests passed. With research disabled, segmentation returned 403 and detector and depth returned 200.

- **2026-12-17 · fix: keep Studio startup deterministic after importing additional networks** Typecheck, three frontend tests and Chromium including reload passed with prior imports. Clean backend 95 passed and two optional skips.

- **2026-12-17 · fix: build Studio without npx on Windows and diagnose missing dashboard files** Linux verification passed with npm run typecheck, npm run build, npm test (3), REAL_VISION=1 pytest -q (99), and Chromium against an extracted prebuilt archive. Windows cmd execution remains unverified.

- **2026-12-17 · feat: handle busy Studio ports and verify local vision inference on Windows** Linux checks passed with REAL_VISION=1 pytest -q (106), npm run typecheck, build and test (3). Chromium exercised two concurrent servers, one with all three real providers and one without weights. Synthetic inference succeeded for all three. Windows cmd remains untested on native hardware.

- **2026-12-17 · feat: analyze a single upload with three real vision models and review cues together** Linux REAL_VISION=1 pytest -q passed 110 tests. Typecheck, build, 3 web tests and Chromium with and without models passed. Combined browser run produced 3 overlays and a temporary route review.

- **2026-12-17 · feat: measure per-class segmentation support and errors on pinned ADE validation data** 115 backend tests passed with REAL_VISION=1. Ten-image evaluation at docs/evaluation/ade10.json includes 2,289,286 labeled pixels. Only one sidewalk-positive image.

- **2026-12-17 · feat: show image-plane sidewalk, road and step coverage for each YOLOS box** 117 backend tests including real CPU models, 3 web tests, typecheck, build and Chromium with and without models passed. car_street smoke linked a truck box with 4.98% sidewalk and 14.59% road label coverage.

- **2026-12-17 · feat: compare sidewalk segmentation on 470 paired ADE frames and publish reproducible Studio results** 122 backend tests, 3 web tests, typecheck, build and both Chromium runs passed. Pooled sidewalk IoU 57.14% ADE and 34.35% Cityscapes. 311 positive images. Same 512 square processor size.

- **2026-12-17 · fix: honor optional surface rating gates across assessments and route simulations** Rule 0.2.0-exp. 129 backend tests, three web tests, typecheck, build and Chromium with and without models passed, including custom profile editing.

- **2026-12-17 · feat: compare one-way route energy with explicit charge and reserve scenarios** 135 backend tests and 3 web tests passed, plus typecheck, build and two Chromium runs with invalid input and a capacity-sensitive 454 m route.

- **2026-12-17 · feat: preserve hypothetical robot profiles across upgrades and SQLite restarts** 137 backend tests and three web tests passed. Both Chromium runs covered download, edited JSON restore, selection and continued vision use. Verified SQLite reopen and public profile isolation.

- **2026-12-17 · perf: index SQLite graph summaries and isolate private networks from public demos** 141 backend tests, three web tests, typecheck, build and both Chromium scenarios passed. Monaco warm catalog median 275.30 to 4.02 ms, health 257.84 to 3.65 ms. Legacy first catalog call 692.27 ms.

- **2026-12-17 · feat: rank alternative corridors by exposure and export distance trade-offs** 143 backend tests, 3 web tests, typecheck, build and two Chromium scenarios passed. Verified alternative download inputs and ranking.

- **2026-12-17 · feat: diagnose disconnected, blocked and evidence-limited corridors without changing routes** 146 backend tests, 3 frontend tests, typecheck, build and two Chromium runs passed. Monaco produced a blocked example and a 205-gap evidence-limited example, both no_path.

- **2026-12-17 · build: package a clean committed Studio dashboard and verify a fresh ZIP offline** Two independent packages of 2c4830d matched byte-for-byte on Linux. Tested SHA-256, extraction into a path with spaces, CRLF launchers, port fallback, dashboard and evaluation without weights.

### 2026-12-17 — Milestone v0.5 (Unified Core)
- **Milestone:** v0.5 — Unified Core (Consolidation of `dev/evidence-studio` + `main` M8)
- **Integration Branch:** `integration/v0.5-unified-core` -> `main` after pre-merge local + GitHub Chromium CI gate
- **Independent Verification of `dev/evidence-studio` (`563e244`) Baseline:**
  - `cd web && npm run typecheck && npm run build && npm test` -> `3 passed, 0 failed`
  - `cd backend && pytest -v` -> `143 passed, 3 skipped` (optional Depth Anything / YOLOS weights not cached locally)
  - `urban_report` verification on `docs/evaluation/urban_counts.jsonl` -> verified 470 paired images (`sidewalk` ADE IoU `57.14%` vs Cityscapes `34.35%`; `road` ADE IoU `80.05%` vs Cityscapes `70.98%`)
- **Unified v0.5 Files Created/Updated:**
  - Backend core & providers: `backend/robotready/core/custom_profiles.py`, `backend/robotready/providers/geo/osm_importer.py`, `backend/robotready/providers/geo/city.py`, `backend/robotready/providers/vision/privacy.py`, `backend/robotready/api/app.py`
  - Studio UI & tests: `web/index.html`, `web/src/types.ts`, `web/src/api.ts`, `web/src/main.ts`, `web/src/styles.css`, `web/tests/contract.test.mjs`
  - Infra & backend tests: `Dockerfile`, `.github/workflows/verify.yml`, `backend/tests/test_custom_profiles.py`, `backend/tests/test_vision_privacy.py`, `backend/tests/test_ci_workflow.py`, `backend/tests/test_unified_v05.py`
  - Docs: `docs/ROADMAP.md`, `TASKS.md`, `DECISIONS.md`, `PROJECT_STATE.md`, `README.md`
- **Unified Pre-Merge Commands & Verified Outcomes:**
  - `cd web && npm run typecheck && npm run build && npm test` -> `4 passed, 0 failed`
  - `cd backend && pytest -v` -> `160 passed, 3 skipped in 10.12s`
  - `cd backend && python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A` -> exit `0` (`['S01', 'S02', 'S05']`, `454.0 m`, cost `607.37`, Rule `0.2.0-exp`)
  - `cd backend && python3 -m robotready.providers.vision.urban_report ../docs/evaluation/urban_counts.jsonl` -> exit `0` (`470` images verified)
- **Next Ticket:** `v0.6 — AI Intelligence` (commercially licensed multi-model CV weights, calibrated evidence fusion, and bulk field-survey ingestion/validation schemas).

- **2026-12-17 · feat(geo): index Eskişehir OSM pilot and package Türkiye overview** 165 backend tests pass, including real vision and city API regressions.

- **2026-12-17 · feat(studio): make Türkiye the home map and plan routes on the Eskişehir network** 165 Python and four web tests passed. Playwright passed map and lab flows with three real models and again without weights.

- **2026-12-17 · fix(geo): exclude restricted nodes and paved stairs from incompatible routes** 166 Python and four web tests passed. Both Playwright modes passed. Corrected pilot result 61 blocked, 2650 unknown.

- **2026-12-17 · feat(map): surface paved survey corridors and shared paths with Copernicus context** 2839 pilot edges, 61 blocked and 2778 unknown. 167 backend and four web tests pass plus Playwright in both vision modes.

- **2026-12-17 · feat(map): inspect licensed Eskişehir photos and link local vision notes to nearby paths** Nine attributed Commons previews and pinned YOLOS summaries. 170 backend and 4 web tests passed plus Playwright with and without real weights.

- **2026-12-17 · feat(map): link segment endpoints and midpoint to manual Street View review** Inspector opens Google Maps on demand. Passed 170 backend and 4 web tests plus Chromium map and Studio runs with three models and without models.

- **2026-12-18 · docs(foundation): audit map runtime and compare spatial storage and rendering stacks** Verified baseline at 00e0990 with real and absent models. See docs/TECHNOLOGY_RESEARCH.md.

- **2026-12-18 · feat(lake): inventory authorized snapshots and migrate a private indexed SQLite catalog** Three lake tests passed and CLI discovery refused pixel access without declaration.

- **2026-12-18 · feat(lake): checkpoint CPU vision batches and review uncertain regional associations** 5 lake tests passed. Measured 9 licensed real, 100/1000/10000 synthetic inputs including two process kills.

- **2026-12-18 · feat(studio): browse bounded private camera points and inspect associated observations** Six lake tests, typecheck/build and Chromium at 1440 and 390 px passed with 100 synthetic and nine real three-model photos.

- **2026-12-18 · feat(geo): load named regional partitions and preserve Sazova interior OSM edges** Verified 1494 Sazova edges, 151 junctions. 178 backend and four web tests passed plus both Chromium runs.

- **2026-12-18 · feat(lake): bind external sidecars to source snapshots and validate ONNX device selection** 181 Python and 4 web tests passed, Chromium Studio and map with and without weights, plus desktop/mobile-width lake flows with real and synthetic images.

- **2026-12-18 · feat(lake): preflight Turkish image manifests and quarantine conflicting GPS observations** 192 Python tests including real models and 4 web tests passed. Studio and map Chromium with and without weights, plus synthetic lake desktop/mobile-width flows passed.

- **2026-12-18 · feat(geo): explain ambiguous camera matches and guard parallel paths and region boundaries** 204 backend and four web tests passed. Chromium verified model and no-model Studio plus local previews on both screen sizes. See docs/FOUNDATION.md for 100k image restart and million-position viewport results.

- **2026-12-18 · feat(lake): inspect full-sphere panoramas as six independent perspective views** 207 backend and four web tests passed. Chromium map and Studio passed with and without models. Synthetic panorama selector passed at 1440 and 390 px.

- **2026-12-18 · feat(lake): audit filename coordinates offline and reconcile opted-in camera positions** 221 backend and 4 web tests passed. Chromium map review exercised a filename-only synthetic panorama at 1440 and 390 px. Generated 179686 synthetic paths with the same coordinate pair and counted them in 3.67 s including catalog lookup, excluding disk traversal and image decoding.

- **2026-12-18 · feat(atlas): add northern Eskişehir OSM pilot and test regional switching** 214 network edges, 8825 context features. 222 backend and 4 frontend tests passed. Map and Studio passed Chromium with and without model weights.

- **2026-12-18 · docs: audit the intelligence pipeline and compare seven navigation projects** Baseline eff5ba8 passed 222 backend and 4 web tests plus both browser configurations.

- **2026-12-18 · feat(map): replay stored observations and panorama cues against robot constraints** 26 targeted tests and TS check passed. Chromium at 1440 and 390 px exercised nine Commons images with three CPU models and separately one synthetic panorama. Desktop switched profiles and showed 0.75 then 1.1 m.

- **2026-12-18 · feat(lake): add bounded visual retrieval and opt-in local semantic review** 30 targeted tests and real Chromium map flow passed. Nine CPU jobs in 20.72 seconds. Zero semantic hits, nine ambiguous positions. See docs/EVALUATION.md.

- **2026-12-18 · feat(routes): rank eligible alternatives by evidence deficit or modeled risk** 230 backend tests, 4 web tests and both Chromium configurations passed.

- **2026-12-18 · feat(map): inspect cached detection and segmentation layers with coverage emphasis** 231 backend tests with real providers (two upstream deprecations), four web tests and both Chromium configurations passed. Verified the private nine-image overlay flow and synthetic recovery after 32 of 1000 and 10000 jobs.

- **2026-12-18 · feat(map): review unlinked sidewalk cues by camera and panorama angle** 233 backend tests with real providers (two dependency warnings), 4 web tests and both Chromium configurations passed. Private browser tests covered a synthetic panorama review and nine Commons photos, five unlinked sidewalk cues before the test association.

- **2026-12-18 · feat(map): preview local filename coverage and nearby camera candidates** Private filename map, Windows picker and temporary R-tree. REAL_VISION=1 pytest 239 passed, two dependency warnings. Typecheck, build, 4 web tests, Chromium with and without models and dedicated inventory checks at 1440 and 390 passed. Synthetic 179686 and 1000000 name benchmarks in docs/EVALUATION.md.

- **2026-12-18 · feat(map): show offline regional streets beyond pilot limits and zoom numbered camera clusters** Eskişehir regional display cells and opt-in OSM tiles. 241 backend tests, 4 web tests, Chromium map and Studio with and without weights, 1440/390 inventory and raster fallback tests passed. Raster service mocked. 71,171 display ways across the regional crop.

- **2026-12-18 · docs: hand off RobotReady architecture, operating procedures and validation gates in Turkish** Handoff docs/DEVIR_TR.md and docs/YENI_OTURUM_TR.txt. Studio c4990e9 verified from a clean extraction with 8765 occupied. The source-only archive omits data and weights.

- **2026-12-20 · feat(map): measure unique camera coverage and focus the busiest area outside pilots** 242 backend tests, four web tests, build and Chromium 1440/390 coverage checks passed. Synthetic 179686 names indexed in 4.77 s without file I/O on images.

- **2026-12-20 · feat(map): compare robot constraints, missing evidence and changed segments on a fixed area** Cornell, RampNet and Tile2Net review in docs/ROBOTABILITY_TR.md. 242 backend tests, 5 web tests, dual Chromium runs with and without weights including desktop and mobile comparison passed.

- **2026-12-23 · feat(archive): open completed panorama inventories with one scan and anonymous totals** Arsiv-Baslat.cmd selects the source once. REAL_VISION=1 pytest -q passed 243 tests, 8 coverage tests repeated after formatting. Verified Linux launch over Studio a0c5694 and 179686 synthetic names, no Windows hardware test.

- **2026-12-23 · fix(studio): check complete archive installation and verify snapshot startup in release ZIP** 8 coverage tests passed. ZIP verification now starts both local and single-scan modes from clean extractions.

- **2026-12-23 · feat(panorama): preview five authorized local panoramas on the Eskişehir map** Preview-only trial. REAL_VISION=1 pytest -q passed 248 tests with 2 warnings, typecheck/build and 5 web tests passed. Synthetic Playwright passed at 1365 and 390 pixels, including wraparound.

- **2026-12-23 · fix(panorama): decode 16K JPEG trials at reduced resolution and explain failures** REAL_VISION=1 pytest -q passed 250 tests with two dependency warnings. Five synthetic 16384 x 8192 JPEGs reproduced 0 ready before the change, then 5 ready and 30 views in the same lake. Reopening reused results.

- **2026-12-23 · feat(panorama): add opt-in CPU SegFormer surface overlays for five local samples** Windows user reported 5 previews and 30 angles in 16.1 s, without inference. New surface trial tested with REAL_VISION=1 pytest -q (252 passed), 5 web tests, typecheck and Chromium 1365/390 with real CPU SegFormer on synthetic 16K panoramas.

- **2026-12-23 · feat(panorama): benchmark 100 local cameras with five-sample reuse and resume** Real SegFormer synthetic run with 100 unique panoramas, 600 views, resumed after 8 cameras. Backend tests 255 passed. Chromium 1365/390 checked 100 pins with six distinct charts.

- **2026-12-24 · feat(map): inspect offline street candidates from saved panorama trials** Windows user reported 100/100 cameras, 600 views, 88 with no nearby pedestrian candidate and 12 ambiguous. Saved street review tested with REAL_VISION=1 pytest -q (257 passed), npm typecheck and 5 web tests. Chromium 1365/390 reopened 100 synthetic positions with originals offline.

- **2026-12-24 · feat(review): save private per-angle sidewalk notes and optional street sides** Windows user saw 28 single and 72 multi-way candidates, including all 88 cameras without nearby pedestrian candidates. REAL_VISION=1 pytest -q passed 258 tests. TypeScript, 5 web tests and Chromium 1365/390 passed with the source folder offline, including write, revisit, reset and return to the full list.

- **2026-12-24 · feat(review): guide a small street audit and export aggregate agreement metrics** User confirmed the Windows note launcher started. No user judgments were provided. REAL_VISION=1 pytest -q passed 260 tests. TypeScript, 5 web tests and Chromium 1365/390 passed on synthetic cameras, including review navigation and JSON export.

- **2026-12-24 · feat(review): revisit missing street choices without replacing sidewalk judgments** Reproduced the completed-but-unassigned case with synthetic metadata. REAL_VISION=1 pytest -q passed 262 tests. TypeScript, 5 web tests and Chromium 1365/390 passed, including cancel, adjacent views, explicit street selection and unchanged aggregate visibility counts.

- **2026-12-24 · feat(coverage): audit offline street candidates across a filename-only archive** Added Arsiv-Sokak.cmd, filtered private map pins and coordinate-free counts. REAL_VISION=1 pytest -q passed 271 tests, TypeScript and 5 web tests passed. Chromium at 1440 and 390 exercised ordinary inventory, offline audit and JSON export. Synthetic 41,527 and 179,686 name runs matched the existing street lookup on 100 sampled groups each. See docs/EVALUATION.md.

- **2026-12-24 · feat(sample): plan a bounded stratified geographic evaluation sample without AI or image reads** Added `backend/robotready/lake/sample_plan.py`, `Arsiv-Orneklem.cmd`, `--streets-dir`/`--sample`/`--sample-seed` CLI flags, `sampled` API filter, map filter/reset UI and coordinate-free `sample-plan-v1` export (`RobotReady-orneklem-plani.json`). Existing `panorama_trial.sample()` 5/100 trials and local notes remain untouched. `pytest -q` passed 272 tests (7 skipped without optional weights/fixtures, 2 dependency warnings); `web` typecheck, build and 5 contract tests passed. Fixed pre-existing `#report button` selector collision in `web/tests/lake_browser.py` line 111 (`buttons.filter(has_text=seg).first.click()`); Chromium passed `browser.py`, all 6 `coverage_browser.py` runs (1440/390 px for `streets=False`, `streets=True`, and `sample=3` using synthetic street cells), and both standard and `TEST_PANORAMA=1` `lake_browser.py` runs (1440/390 px). Synthetic 41,527 and 179,686 name benchmarks with `--synthetic-streets --sample 1000` measured 3.529 s / 48,320 KiB RSS and 15.065 s / 57,324 KiB RSS respectively (100/100 street reference checks each). See docs/EVALUATION.md.

- **2026-12-24 · feat(sample): audit permitted sample subsets for representation, diversity and file errors** Added `exclude_ids` holdout to `sample_plan.select()`, `backend/robotready/lake/sample_audit.py`, `backend/robotready/sample_audit.py` CLI, `Orneklem-Denetle.cmd`, `verify_package.py` checks, and `backend/tests/test_sample_audit.py` (7 tests). Keeps `panorama_trial.sample(root, 100)` read-only as an independent control group and gates optional header inspection behind verified `Rights`. `pytest -q` passed 279 tests (7 skipped, 2 warnings); `web` typecheck, build, 5 contract tests, and all Chromium runs (`coverage_browser.py` 6/6, `browser.py`, standard and `TEST_PANORAMA=1` `lake_browser.py`) passed. Synthetic 120-name CLI smoke test held out 72 control locations (`overlap=0`) and selected 48/48 eligible locations in 0.04 s with zero image reads. See docs/EVALUATION.md.

- **2026-12-24 · feat(lake): verify worker crash recovery, disk relocation and model-version isolation** Factored `store.lock(home)`, added `backend/robotready/lake/relocate.py`, wired `relocate` into `robotready.lake` CLI, and added `backend/tests/test_worker_resilience.py` (5 tests covering pause/resume, `os._exit(42)` subprocess crash lock release/recovery, verified disk relocation rejecting mismatched rights/files/digests, model-revision isolation across `writer()`/`relocate()`/`trial_cache.seed()`/`street_notes`, and corrupt-file + SQLite `backup()` integrity). `pytest -q` passed 284 tests (7 skipped, 2 warnings); `web` typecheck, build, 5 contract tests, and all Chromium runs (`coverage_browser.py` 6/6, `browser.py`, standard and `TEST_PANORAMA=1` `lake_browser.py`) passed. See docs/EVALUATION.md.

- **2026-12-24 · feat(review): add human-verified reference schema and abstention evaluator for complex streets** Added `backend/robotready/lake/reference_set.py` (`reference-set-v1` / `reference-eval-v1`), `backend/robotready/reference_eval.py` CLI (`validate`, `evaluate`, `export-notes`), `verify_package.py` component checks, and `backend/tests/test_reference_set.py` (7 tests). Preserved `spatial.py`, `street_notes.py`, `street_report.py`, and `panorama_trial.sample()` 5/100 trials unchanged. Offline synthetic probe on committed `osm_city_eskisehir` (6 synthetic poses across parallel, junction, opposite-sidewalk, single-street, panorama, and no-heading cases) passed `--fail-on-false-auto` with 5/5 abstentions, 1/1 match, and 0 false auto-assignments (`synthetic_only=true`). `pytest -q` passed 291 tests (7 skipped, 2 upstream warnings in 54.00s); `web` typecheck, build, 5 contract tests, and all Chromium runs (`coverage_browser.py` 6/6, `browser.py`, standard and `TEST_PANORAMA=1` `lake_browser.py`) passed. See docs/EVALUATION.md.

- **2026-12-24 · feat(geo): add regional OSM pedestrian merge, topology audit and parallel-edge verification** Centralized `is_pedestrian_or_sidewalk_candidate_way()` in `osm_importer.py` (re-exported by `city.py`, opt-in `pedestrian_only=False` default), added `backend/robotready/providers/geo/topology.py` (`network-topology-v1`), `backend/robotready/network_audit.py` CLI (`inspect`, `merge`, `audit-file`), `scripts/map_city.py` integrity gate, `verify_package.py` checks, and `backend/tests/test_regional_topology.py` (5 tests). Preserved committed `data/osm/atlas/*.meta` packs untouched. Audited all 3 Eskişehir packs (`PASS`, `display_lines_promoted=0`) and their 3-pack union (`4,366` unique nodes, `140` shared raw nodes, `4,413` segments, `63,613.46 m`, `7` cross-boundary ways, `0` invented bridges, `2,443` parallel footway pairs, `6` centerline-near-footway pairs, `65` blocked / `4,348` unknown / `0` compatible; Center↔Kuzey bridge component crosses blocked `steps`/restricted `footway` segments). `pytest -q` passed 296 tests (7 skipped, 2 upstream warnings in 49.78s); `web` typecheck, build, 5 contract tests, and all Chromium runs (`coverage_browser.py` 6/6, `browser.py`, standard and `TEST_PANORAMA=1` `lake_browser.py`) passed. See docs/EVALUATION.md.

- **2026-12-24 · feat(compare): replay shared observations across robot profiles, compare routes and verify cities uniformly** Added `backend/robotready/core/compare.py` (`route-compare-v1`), `backend/robotready/city_verify.py` (`city-verification-v1`), optional `assessments` override in `core/gaps.py`, `Region.from_dataset()` in `lake/spatial.py`, `POST /v1/routes/compare` in `api/app.py` (allowlisted for read-only `ROBOTREADY_PUBLIC_DEMO=1` in `api/limits.py`), responsive `#compare-routes` / `#route-profile-compare` UI table in `web/src/{compare.ts,map.html,atlas/map.css,map.ts}` (preserving `compareSegments()` and `#results`), `verify_package.py` component checks, and `backend/tests/test_route_compare.py` (5 tests). Fixed async `#inventory-fit` viewport-settle wait race in `web/tests/coverage_browser.py`. Verified `city_verify --strict` exit 0 across all 3 Eskişehir packs and raw `data/osm/sultanahmet_micro_osm.json` (`strict_found=0`, `display_lines_promoted=0`, `0` false auto-assignments, `routing_verified=false`, `ground_truth_for_city=false`). `pytest -q` passed `301 passed, 7 skipped, 2 warnings` (`test_route_compare.py` `5 passed`); `web` typecheck, build, and `6/6` contract tests passed; all 4 Chromium suites (`coverage_browser.py` 6/6, `browser.py` + desktop/390 px `map_first.py`, `lake_browser.py`, `TEST_PANORAMA=1 lake_browser.py`) passed. See docs/EVALUATION.md.

- **2026-12-24 · chore(release): add route comparison JSON export, city verify launcher, CI gates and Windows playbook** Added `#compare-routes-export` (`RobotReady-rota-karsilastirma.json`) inside `#route-profile-compare` (preserving `#results` button count) with download verification in `web/tests/map_first.py`, CRLF Windows launcher `Sehir-Dogrula.cmd`, unconditional launcher/module checks + `POST /v1/routes/compare` + `city_verify --all-packs --strict` inside `scripts/verify_package.py`, full CI parity (`network_audit`, `city_verify`, `coverage_browser.py`, `package_studio.py`, `verify_package.py`) in `.github/workflows/verify.yml`, CRLF/launcher assertions in `backend/tests/test_ci_workflow.py`, and Turkish operational sections + ordered 5-step Windows return checklist in `docs/LOCAL_START_TR.md` and `README.md`. Verified `web` typecheck/build/`6/6` contract tests, `pytest -q` (`302 passed, 7 skipped, 2 warnings in 62.62s`), all CLI gates (`network_audit merge`, `city_verify --all-packs --strict`, Sultanahmet raw `--strict`), and all 4 Chromium suites (`coverage_browser.py` 6/6, `browser.py` + `#compare-routes-export`, `lake_browser.py`, `TEST_PANORAMA=1 lake_browser.py`).





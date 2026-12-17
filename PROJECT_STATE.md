# Current project state

- Project: RobotReady
- Baseline: v0.4 M8 dashboard integration, custom profiles, live OSM micro-bbox, vision privacy/compliance, and CI implemented
- Status: M0–M8 complete, verified, and ready for push to `github.com/strovem/robotready`.
- Scope: technical prototype + calibration/adapter/persistence + what-if/Pareto/export + custom profile/OSM/privacy/CI + full TypeScript UI; field campaign and commercial launch deferred.
- Current milestone: M8 complete
- Next action: Field survey calibration with user-authorized data or commercial vision checkpoint swap when explicitly requested by user.
- Decisions: modular Python monolith (`robotready`) with Pydantic v2, NetworkX, FastAPI, SegFormer-B0 ONNX (CPU), ODbL-1.0 OSM micro-importer (<=0.005 deg/side), TypeScript local SVG dashboard (`web/dist`) connected to M6–M8 panels, ground-truth calibration & ±20% weight sensitivity evaluator, terrain/connectivity adapters, SQLite dataset/profile/route-audit persistence, what-if remediation planner, K-shortest Pareto route & readiness matrix analyzer, WGS84 GeoJSON/Markdown audit exporters, vision KVKK/license compliance auditor, and GitHub Actions CI.
- Tests executed: backend `pytest -v` (`119 passed`), offline CI filter `pytest -v -k "not test_real_segformer_onnx_inference_on_authorized_sample and not test_vision_api_status_and_real_analyze_endpoints"` (`117 passed, 2 deselected`), frontend `npm run typecheck && npm run build && npm test` (`5 passed`), CLI `python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A` (`exit 0`).
- Model weights installed: `Xenova/segformer-b0-finetuned-ade-512-512` quantized ONNX (`4.4 MB`, rev `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`, upstream `nvidia/segformer-b0-finetuned-ade-512-512` non-commercial research license) in gitignored `models/weights/segformer_b0_ade20k/`.
- Real data imported: `osm_sultanahmet_pedestrian_v1` (28 nodes, 22 ways, ODbL-1.0) + local `geojson_sample_micro_v1` (CC0-1.0) + 5 authorized vision evaluation samples (`data/manifests/vision_manifest.json`).
- Known limitations: SegFormer weights are non-commercial research licensed (`commercial_deployment_allowed=False`); vision evaluation is qualitative only (mask mIoU helper runs on supplied masks, no field precision/recall yet); monocular imagery yields null metric dimensions; demo/custom hypothetical profiles, weights, and what-if interventions are simulated; no field validation.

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

### 2026-12-17 — Milestone M8 (Dashboard UI Integration, Custom Profiles, Live OSM Guardrails, Vision Privacy/Compliance & CI)
- **Milestone:** M8 — Full Web UI Integration, Custom Profile/OSM Endpoints, Vision Privacy/License Compliance & CI
- **Files created/updated:**
  - Core, Storage & Vision Privacy: `backend/robotready/core/custom_profiles.py`, `backend/robotready/providers/vision/privacy.py`, `backend/robotready/providers/storage/sqlite_store.py`, `backend/robotready/api/app.py`
  - Frontend (`web/`): `web/src/types.ts`, `web/src/api.ts`, `web/index.html`, `web/src/styles.css`, `web/src/main.ts`, `web/tests/contract.test.mjs`
  - CI, Tests & Docs: `.github/workflows/ci.yml`, `backend/tests/test_custom_profiles.py`, `backend/tests/test_vision_privacy.py`, `backend/tests/test_ci_workflow.py`, `backend/tests/test_m8_api.py`, `TASKS.md`, `PROJECT_STATE.md`, `DECISIONS.md`, `README.md`
- **Commands executed & outcomes:**
  - `npm run typecheck && npm run build && npm test` (in `/home/antigravity/web`) -> `tsc --noEmit` 0 errors, rebuilt `web/dist`, `5 passed, 0 failed`
  - `pytest -v` (in `/home/antigravity/backend`) -> `119 passed, 1 warning`
  - `pytest -v -k "not test_real_segformer_onnx_inference_on_authorized_sample and not test_vision_api_status_and_real_analyze_endpoints"` (in `/home/antigravity/backend`) -> `117 passed, 2 deselected, 1 warning`
  - `python3 -m robotready.cli --profile narrow_robot_v1 --start N_HUB --end N_DEST_A` (in `/home/antigravity/backend`) -> exit 0 (`['S01', 'S02', 'S05']`, `454.0 m`, cost `607.37`)
- **Blockers:** None (existing non-commercial NVIDIA SegFormer weight restriction explicitly surfaced via `GET /v1/vision/compliance`).
- **Next ticket:** Field ground-truth survey calibration with user permission or commercial-license vision weight swap.

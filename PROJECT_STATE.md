# Current project state

- Project: RobotReady
- Baseline: v0.1 M3 vision pipeline implemented
- Status: M0–M3 complete and verified; M4–M5 not started.
- Scope: technical MVP only; field work and commercial presentation deferred.
- Current milestone: M3 complete (next: M4 — Local dashboard)
- Next action: Build M4 TypeScript web dashboard connected to FastAPI endpoints with local geometry fallback, profile switching, segment inspection, routing, and explicit vision status.
- Decisions: one modular Python backend (`robotready`) with Pydantic v2 (`2.14.3`), NetworkX (`3.7`), FastAPI (`0.163.2`), httpx (`0.29.0`), numpy (`2.5.5`), and onnxruntime (`1.32.0`); SegFormer-B0 quantized ONNX (`Xenova/segformer-b0-finetuned-ade-512-512`, ~4.4 MB, CPU-only) kept strictly separate from simulated test mock; metric dimensions from monocular images remain `null`; raw uploads never persisted.
- Tests executed: `pytest -v` in `/home/antigravity/backend` — 47 passed in 3.16s (`test_api.py`, `test_geo_import.py`, `test_models.py`, `test_profiles.py`, `test_route.py`, `test_score.py`, `test_synthetic_fixture.py`, `test_vision.py`); 5-image real inference run via `python3 -m robotready.providers.vision.setup_model`.
- Model weights installed: `Xenova/segformer-b0-finetuned-ade-512-512` quantized ONNX (`4.4 MB`, rev `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`, upstream `nvidia/segformer-b0-finetuned-ade-512-512` non-commercial research license) in gitignored `models/weights/segformer_b0_ade20k/`.
- Real data imported: `osm_sultanahmet_pedestrian_v1` (28 nodes, 22 ways, ODbL-1.0) + local `geojson_sample_micro_v1` (CC0-1.0) + 5 authorized vision evaluation samples (`data/manifests/vision_manifest.json`).
- Known limitations: SegFormer weights are non-commercial research licensed; vision evaluation is a 5-image qualitative smoke log with no precision/recall validation; monocular images do not measure metric width/slope/step; frontend dashboard not built yet.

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

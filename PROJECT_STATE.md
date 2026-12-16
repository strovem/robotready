# Current project state

- Project: RobotReady
- Baseline: v0.1 M2 API and geo importers implemented
- Status: M0, M1, and M2 complete and verified; M3–M5 not started.
- Scope: technical MVP only; field work and commercial presentation deferred.
- Current milestone: M2 complete (next: M3 — Vision pipeline)
- Next action: Implement M3 vision provider interface, SegFormer-B0 ONNX CPU inference, licensed sample evaluation, and `/v1/vision/*` endpoints.
- Decisions: one modular Python backend (`robotready`) with Pydantic v2 (`2.14.3`), NetworkX (`3.7`), FastAPI (`0.163.2`), and httpx (`0.29.0`); WGS84 haversine metric length; GeoJSON and policy-compliant ODbL-1.0 OSM micro-importer preserving missing fields as `null` and never assuming road centrelines have sidewalks.
- Tests executed: `pytest -v` in `/home/antigravity/backend` — 41 passed in 1.05s (`test_api.py`, `test_geo_import.py`, `test_models.py`, `test_profiles.py`, `test_route.py`, `test_score.py`, `test_synthetic_fixture.py`).
- Model weights installed: none.
- Real data imported: `osm_sultanahmet_pedestrian_v1` (28 nodes, 22 ways from `api.openstreetmap.org/api/0.6/map.json?bbox=28.9775,41.0078,28.9785,41.0086`, ODbL-1.0) + local sample `geojson_sample_micro_v1` (CC0-1.0).
- Known limitations: OSM tags lack width/slope/step measurements (honestly `null`, yielding `unknown` in strict mode); score weights and demo robot profiles remain hypothetical; no vision weights or frontend yet.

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

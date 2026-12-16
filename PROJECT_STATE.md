# Current project state

- Project: RobotReady
- Baseline: v0.1 M1 deterministic core implemented
- Status: M0 and M1 complete and verified offline; M2–M5 not started.
- Scope: technical MVP only; field work and commercial presentation deferred.
- Current milestone: M1 complete (next: M2 — API and Geo data)
- Next action: Implement M2 FastAPI endpoints and small permitted GeoJSON/OSM data importer without fabricating missing sidewalks or measurements.
- Decisions: one modular Python backend (`robotready`) with Pydantic v2 (`2.14.3`) and NetworkX (`3.7`); pure deterministic segment scoring (`RULE_VERSION = 0.1.0-exp`) with uncertainty-interval blocking/unknown checks and `coverage < 0.60 => null` score; strict Dijkstra graph routing (`cost = length_m * (1 + 2*(100-score)/100)`); offline CLI demo (`python3 -m robotready.cli`); no AI models, API server, or frontend yet.
- Tests executed: `pytest -v` in `/home/antigravity/backend` — 31 passed in 0.45s (`tests/test_models.py`, `tests/test_profiles.py`, `tests/test_synthetic_fixture.py`, `tests/test_score.py`, `tests/test_route.py`); `python3 -m robotready.cli` verified in text and JSON modes.
- Model weights installed: none.
- Real data imported: none (synthetic fixture only).
- Known limitations: score weights, monotonic mappings, and demo robot profiles are hypothetical; synthetic test graph is non-real and not field-validated; no FastAPI endpoints, external OSM imports, vision inference, or frontend yet; Turkey-first and commercial demand unverified.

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

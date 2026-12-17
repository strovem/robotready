# Milestones and acceptance gates

Check off only when acceptance tests have actually run. If a gate cannot pass, mark BLOCKED and document why; do not report completion. Each session executes one milestone and updates PROJECT_STATE.md.

## M0 — Foundation (1 session)
- [x] Inspect runtime and existing repo. Create conventional backend layout, README, .gitignore, .env.example, dependency spec/lock as appropriate. Do not overwrite user work.
- [x] Create validated domain models and two hypothetical robot profiles from DATA_CONTRACT.md.
- [x] Create schema-valid synthetic fixture (8+ edges, alternative links, blocked/unknown cases). No real location or personal data; label all fixture data synthetic.
- [x] Add minimum model/fixture tests, user-facing local setup commands.
**Gate:** install/run tests in available environment; fixture loads, invalid units/ranges reject, provenance and unknown survive round trip. No frontend or model weight download.

## M1 — Deterministic core (1–2 sessions)
- [x] Implement pure score evaluator, hard checks, null/coverage/uncertainty handling, reasons, versioning.
- [x] Implement graph solver for two hypothetical robot profiles with alternate path and no path.
- [x] Create offline CLI demo (profile → assessment → route with evidence).
- [x] Test width threshold, slope, step, obstacle, access, required connectivity, missing and partial evidence, uncertain margins, duplicate IDs, invalid topology, route rerouting, no path, profile comparison.
**Gate:** all tests actually pass, CLI shows different or blocked routes for profiles on synthetic graph; no external keys/network needed.

## M2 — API and Geo data (1–2 sessions)
- [x] Add FastAPI endpoints and typed requests/responses; use existing core, not duplicate logic.
- [x] Implement small GeoJSON importer, then optional policy-compliant independent OSM pedestrian data importer (no Google data). Keep provenance, source terms/attribution, geometry, missing fields.
- [x] Validate CRS/units, geometry and topology. No assumption unknown fields are passable.
- [x] Add endpoint, import and failure tests; API docs and reproducible local startup.
**Gate:** local sample and synthetic fixture supported; actual OSM source only if fetched/licensed, otherwise explicitly blocked. Health, profiles, score, route and no-path behavior verified using real local API tests.

## M3 — Vision pipeline (2–3 sessions)
- [x] Select one suitable pretrained detector/segmenter; record model source, exact revision, dependency and weight license, model classes and local hardware prerequisites.
- [x] Implement provider interface, offline mock for tests, optional real implementation (no automatic large download); pre/postprocessing, image size validation, explicit unavailable state.
- [x] Execute actual inference on at least one authorized/licensed sample after model setup. Keep source manifest and raw output or summary without personal details. Use 5–10 licensed images later for qualitative evaluation if available.
- [x] Translate supported predictions into evidence (observed/estimated with method, unknown measurements remain null). No exact metric dimensions from monocular images.
- [x] Add API upload endpoint only after provider works; test input errors and mock vs actual mode.
**Gate:** real model run with recorded runtime/output (or mark BLOCKED); test mock not reported as successful model inference. No precision, recall or accuracy claim without labeled evaluation.

## M4 — Local dashboard (1–2 sessions)
- [x] TypeScript web app, MapLibre or local graph rendering fallback; connect to actual API.
- [x] Select robot profile, inspect segments, show status + score + coverage + evidence/attribution; choose start/end, run route, show no-path. Distinguish synthetic and imported data.
- [x] Show image analysis only if real provider available; mock/demo explicitly marked.
- [x] Responsive design, visible keyboard interactions and error states, no inert controls.
**Gate:** API-backed user actions work, including profile switch, route failure and unknown status, local browser/manual check and frontend checks if environment allows.

## M5 — QA, reproducibility and release (1–2 sessions)
- [x] Run backend and frontend suites, verify on fresh local install where feasible; record commands/outcomes.
- [x] Update docs: architecture, model/data manifest, scoring limits, reproduction, viewable demo.
- [x] Provide short demo walkthrough and prioritized engineering backlog, no unverified market claims.
**Gate:** supported local demo works from instructions; blockers disclosed; no cloud bill/deployment by default.

## Backlog after MVP
- [x] **M6 — Post-MVP Engineering Core (Calibration, Terrain/Network Adapters & SQLite Store):**
  - [x] Ground-truth calibration & weight sensitivity analyzer (`core/calibration.py`).
  - [x] Terrain observation adapter rejecting regional raster DEM for curb height / short-segment slopes (`providers/terrain.py`) and connectivity observation adapter (`providers/network.py`).
  - [x] Local SQLite dataset persistence & route audit trail (`providers/storage/sqlite_store.py`) wired to `GET /v1/audit/routes` and `POST /v1/datasets/import-geojson`.
  - [x] Automated unit & API integration tests (`tests/test_m6_extensions.py`).
- [x] **M7 — Planning, Trade-Off & Export Extensions (What-If Remediation, Pareto Alternatives, Readiness Matrix & Exporters):**
  - [x] Deterministic what-if infrastructure intervention & corridor remediation planner (`core/whatif.py`) keeping inputs immutable and flagging missing/uncertain attributes for field measurement.
  - [x] K-shortest loop-free Pareto alternative route enumeration and multi-profile readiness matrix (`core/pareto.py`).
  - [x] WGS84 GeoJSON and Markdown engineering audit report exporters (`providers/geo/exporter.py`) preserving provenance, `null` unknowns, and non-operational disclaimers.
  - [x] FastAPI M7 endpoints (`GET /v1/segments/{segment_id}/whatif`, `POST /v1/routes/whatif`, `POST /v1/routes/alternatives`, `GET /v1/matrix`, `GET /v1/export/geojson`, `GET /v1/export/report`) and automated unit + API integration tests (`tests/test_whatif.py`, `tests/test_pareto.py`, `tests/test_exporter.py`, `tests/test_m7_api.py`).
- [x] **M8 — Dashboard Integration, Custom Profiles, Live OSM Micro-Bbox, Vision Privacy/Compliance & CI:**
  - [x] TypeScript dashboard connected to M6–M8 endpoints (`#alt-routes-btn`, `#whatif-route-btn`, `#matrix-box`, `#custom-profile-form`, `#audit-log-box`, dynamic export links, and vision compliance panel) with 5 contract tests (`web/tests/contract.test.mjs`).
  - [x] Validated custom robot profile creation (`core/custom_profiles.py`) with SQLite `profiles` persistence (`providers/storage/sqlite_store.py`) and policy-bounded live OSM micro-bbox import (`<= 0.005` deg/side, `ODbL-1.0`, `null` unknowns) wired to `POST /v1/profiles` and `POST /v1/datasets/import-osm-bbox`.
  - [x] Vision KVKK/GDPR personal & vehicle cue auditing, license compliance classification, and 2D mask benchmark evaluation (`providers/vision/privacy.py`) wired to `GET /v1/vision/compliance` and `POST /v1/vision/audit-privacy`.
  - [x] GitHub Actions CI workflow (`.github/workflows/ci.yml`) building `web/dist` before backend offline pytest + CLI checks, with structural tests (`tests/test_ci_workflow.py`) and isolated API/persistence tests (`tests/test_m8_api.py`).
- Remaining deferred items: actual field ground-truth collection with user permission, commercial vision weight replacement, deployment governance & accessibility audit, mobile scanner, PostGIS multi-city storage, and external stakeholder evaluation.

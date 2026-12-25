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
- Remaining deferred items: actual field ground-truth collection with user permission, commercial vision weight replacement, deployment governance & accessibility audit, mobile scanner, and external stakeholder evaluation.

- **2026-12-17 · docs: audit M7 baseline and sequence research milestones** Audit complete, follow docs/ROADMAP.md.

- **2026-12-17 · fix: verify SegFormer assets and report CPU readiness without mock fallback** Local P0 verified, hosted diagnosis pending runtime access.

- **2026-12-17 · feat: add relative depth, semantic overlays and labeled CPU benchmark** Two-image smoke metrics recorded. Dedicated curb, crossing, damage and motion validation open.

- **2026-12-17 · feat: reconcile segment evidence with conservative intervals and policy review** Review API tested for conflicting observations, mixed provenance and threshold crossing.

- **2026-12-17 · feat: index WGS84 segment envelopes and bound area assessments** Bounded area API ready. City-scale workload validation open.

- **2026-12-17 · fix: preserve parallel corridors and expose bottlenecks and energy scenarios** Parallel options retained in both directions. Energy requires explicit Wh/km.

- **2026-12-17 · feat: edit bounded hypothetical robot profiles across routing and assessments** Local profile editor and schema integrated.

- **2026-12-17 · feat: connect Studio comparison, sensitivity, simulation and report controls** M6 history and sensitivity and M7 planning, matrix and downloads available.

- **2026-12-17 · test: separate offline and research CI and measure a 10000-edge graph** Local benchmark and Chromium checks passed. Remote CI not run.

- **2026-12-17 · build: ship a bounded read-only demo and reproducible local research setup** Local runtime and demo smoke verified. No deployment or remote CI execution.

- **2026-12-17 · fix: retain explicit zero measurements and reject ambiguous direction flags** Verify explicit zero survives import.

- **2026-12-17 · feat: apply user-associated vision cautions to temporary evidence-aware routes** Vision review and measurements reach strict scenario routing without mutating baselines.

- **2026-12-17 · feat: add keyboard map navigation and attributed GeoJSON import to Studio** Local import and keyboard viewport controls ready.

- **2026-12-17 · docs: record clean checkout, CPU, browser and container verification** See docs/ROADMAP.md verification and remaining research gates.

- **2026-12-17 · feat: benchmark a real Monaco pedestrian extract and preserve OSM junctions** Reproducible city extract CLI and benchmark. No physical field claims.

- **2026-12-17 · feat: add independent Apache-2.0 YOLOS detector and fixed-camera motion review** Obstacle boxes and paired frame checks available. Curb, surface and crosswalk localization still require cleared models.

- **2026-12-17 · fix: isolate research weights and report per-provider readiness** Model policy enforced before loading. Hosted service remains inaccessible from this environment.

- **2026-12-17 · fix: keep Studio startup deterministic after importing additional networks** Regression test covers dashboard reload after import.

- **2026-12-17 · fix: build Studio without npx on Windows and diagnose missing dashboard files** Added Windows launcher and no-PATH build coverage. Verify native Windows startup next.

- **2026-12-17 · feat: handle busy Studio ports and verify local vision inference on Windows** Local launcher and optional Apache model installer delivered. Next verify native Windows and evaluate predictions against licensed annotated images.

- **2026-12-17 · feat: analyze a single upload with three real vision models and review cues together** Single-frame combined analysis and partial results shipped. Next evaluate visual cues on licensed labeled imagery.

- **2026-12-17 · feat: measure per-class segmentation support and errors on pinned ADE validation data** Reproduced pooled and per-class metrics. Independent urban labels and calibrated depth still missing.

- **2026-12-17 · feat: show image-plane sidewalk, road and step coverage for each YOLOS box** Numbered boxes and semantic area shares shipped. Ground contact, physical clearance and curb localization remain unknown.

- **2026-12-17 · feat: compare sidewalk segmentation on 470 paired ADE frames and publish reproducible Studio results** Completed 940 CPU inferences. Counts, sample support and uncertainty are accessible without weights. An independent local pedestrian dataset remains open.

- **2026-12-17 · fix: honor optional surface rating gates across assessments and route simulations** Surface threshold now participates in strict and alternative routing when explicitly enabled. Missing and uncertain inputs remain unresolved.

- **2026-12-17 · feat: compare one-way route energy with explicit charge and reserve scenarios** Linked battery Wh and nominal or high consumption scenarios. No manufacturer assumptions or terrain model.

- **2026-12-17 · feat: preserve hypothetical robot profiles across upgrades and SQLite restarts** Portable 64 KiB profile JSON and opt-in SQLite persistence. Default remains in-memory.

- **2026-12-17 · perf: index SQLite graph summaries and isolate private networks from public demos** Added reproducible snapshot benchmark and migration tests. Direct, area, route, matrix and list visibility checks covered.

- **2026-12-17 · feat: rank alternative corridors by exposure and export distance trade-offs** Expose affected metres, unverified subset and extra distance. Compare a penalty scenario to the unmodified baseline.

- **2026-12-17 · feat: diagnose disconnected, blocked and evidence-limited corridors without changing routes** Added a separate strict diagnostic and JSON checklist. Preserve profile limits, directed links, parallel choices and evidence IDs.

- **2026-12-17 · build: package a clean committed Studio dashboard and verify a fresh ZIP offline** Release tooling versioned. Native Windows shell execution and independent field validation remain outstanding.

## Unified Platform Roadmap (v0.5–v1.0)
- [x] **v0.5 — Unified Core:** Losslessly consolidate `dev/evidence-studio` research core and `main` M8 modules via `integration/v0.5-unified-core`; add OSM `sidewalk=*` unknown candidate policy without carriageway-width fabrication (`osm_importer.py`, `city.py`), `POST /v1/datasets/import-osm-bbox` + Studio `#osm-bbox-import`, multi-provider KVKK/license compliance (`GET /v1/vision/compliance`, `POST /v1/vision/audit-privacy`), extended `ProfileCreatePayload` on `POST /v1/profiles`, portable `Dockerfile`, and unified CI (`.github/workflows/verify.yml`).
- [ ] **v0.6 — AI Intelligence:** Commercially licensed CV model weights, cross-model evidence fusion, and bulk field-survey ingestion/validation schemas.
- [ ] **v0.7 — Physics Engine:** Grade/mass/payload energy model, turning envelope & ground clearance checks, and junction/crossing transitions.
- [ ] **v0.8 — Urban Intelligence:** City-scale corridor & gap analytics and survey reconciliation workflows.
- [ ] **v0.9 — RobotReady Studio:** High-scale MapLibre GL interactive geospatial Studio.
- [ ] **v1.0 — Validated Platform:** Multi-user persistence/auth, field ground-truth calibration, and production benchmarks.

- **2026-12-17 · feat(geo): index Eskişehir OSM pilot and package Türkiye overview** Connect map, route picker and inspection UI to city packs.

- **2026-12-17 · feat(studio): make Türkiye the home map and plan routes on the Eskişehir network** Field measurements, more cities and independent validation remain open.

- **2026-12-17 · fix(geo): exclude restricted nodes and paved stairs from incompatible routes** Add measured attributes before interpreting compatibility, expand packs separately.

- **2026-12-17 · feat(map): surface paved survey corridors and shared paths with Copernicus context** Check municipal geometry licensing and obtain edge-level measurements for shortlisted paths.

- **2026-12-17 · feat(map): inspect licensed Eskişehir photos and link local vision notes to nearby paths** Need current and independently verified street-level coverage. Public archive is historical and not representative.

- **2026-12-17 · feat(map): link segment endpoints and midpoint to manual Street View review** Implemented optional external panorama inspection with endpoint and midpoint URL checks. Corridor clearance remains unverified.

- **2026-12-18 · docs(foundation): audit map runtime and compare spatial storage and rendering stacks** Next gate is permission-aware inventory and resumable jobs.

- **2026-12-18 · feat(lake): inventory authorized snapshots and migrate a private indexed SQLite catalog** Inventory and backup foundation in docs/FOUNDATION.md. Next process bounded batches.

- **2026-12-18 · feat(lake): checkpoint CPU vision batches and review uncertain regional associations** Next show limited private previews and unresolved observations in Studio.

- **2026-12-18 · feat(studio): browse bounded private camera points and inspect associated observations** CLI-to-map checks added to CI. Next improve geographic pack boundaries.

- **2026-12-18 · feat(geo): load named regional partitions and preserve Sazova interior OSM edges** Keep regional boundary nodes and select Sazova independently. Cross-pack routing remains open.

- **2026-12-18 · feat(lake): bind external sidecars to source snapshots and validate ONNX device selection** See docs/LOCAL_START_TR.md for Windows sample workflow. Await authorized sample and independent labels before scaling.

- **2026-12-18 · feat(lake): preflight Turkish image manifests and quarantine conflicting GPS observations** Next: inspect a small permitted user sample with preflight before expanding adapters.

- **2026-12-18 · feat(geo): explain ambiguous camera matches and guard parallel paths and region boundaries** Run preflight on an authorized representative sample before any broader import. Real disk throughput and labelled GPS accuracy remain open.

- **2026-12-18 · feat(lake): inspect full-sphere panoramas as six independent perspective views** Verify projection, source terms and original metadata before importing third-party panoramas.

- **2026-12-18 · feat(lake): audit filename coordinates offline and reconcile opted-in camera positions** Confirm actual basename syntax, WGS84, capture permissions and coverage before a small completed snapshot. No archive processing yet.

- **2026-12-18 · feat(atlas): add northern Eskişehir OSM pilot and test regional switching** Evaluate street context associations for unmatched cameras separately from routing edges. Preserve unknown sidewalk geometry.

- **2026-12-18 · docs: audit the intelligence pipeline and compare seven navigation projects** Preserve view cues and replay environment observations against selected profiles.

- **2026-12-18 · feat(map): replay stored observations and panorama cues against robot constraints** Add opt-in retrieval and review queue without changing route status.

- **2026-12-18 · feat(lake): add bounded visual retrieval and opt-in local semantic review** Compare route ranking policies, then collect labeled camera associations before changing routing permissions.

- **2026-12-18 · feat(routes): rank eligible alternatives by evidence deficit or modeled risk** Provide opt-in compact model overlays in private camera inspector.

- **2026-12-18 · feat(map): inspect cached detection and segmentation layers with coverage emphasis** Confirm local rights and operate a bounded 100-image pilot with independent association labels. See docs/ROADMAP.md.

- **2026-12-18 · feat(map): review unlinked sidewalk cues by camera and panorama angle** Validate relative camera bearings, overlapping views and independent sidewalk references before producing geometry.

- **2026-12-18 · feat(map): preview local filename coverage and nearby camera candidates** Validate a small rights-cleared set for overlap, wrong-street matches, camera metadata and geographic alignment before archive processing.

- **2026-12-18 · feat(map): show offline regional streets beyond pilot limits and zoom numbered camera clusters** Check the release on Windows. Validate an authorized small panorama sample separately from display coverage. Plan stable cross-cell network identifiers.

- **2026-12-18 · docs: hand off RobotReady architecture, operating procedures and validation gates in Turkish** Start with section 10, P0. Compare unique coordinates against pilot overlap before extending the graph.

- **2026-12-20 · feat(map): measure unique camera coverage and focus the busiest area outside pilots** Validate the highest-density outside area with an authorized snapshot before adding an adjacent pedestrian pack.

- **2026-12-20 · feat(map): compare robot constraints, missing evidence and changed segments on a fixed area** Collect independent width, step and incline evidence or licensed labels for a small Eskişehir validation set before adopting any new model.

- **2026-12-23 · feat(archive): open completed panorama inventories with one scan and anonymous totals** Reconcile supported files, rejected names and unique locations before a five-image authorized preflight.

- **2026-12-23 · fix(studio): check complete archive installation and verify snapshot startup in release ZIP** Confirm the aggregate counters on the Windows archive without sharing raw paths.

- **2026-12-23 · feat(panorama): preview five authorized local panoramas on the Eskişehir map** Check five authorized local examples on Windows before model inference or a bigger sample.

- **2026-12-23 · fix(panorama): decode 16K JPEG trials at reduced resolution and explain failures** Check the Windows trial counters against authorized source images before enabling inference.

- **2026-12-23 · feat(panorama): add opt-in CPU SegFormer surface overlays for five local samples** Compare sidewalk predictions with the original views on the five authorized local samples before increasing the trial size.

- **2026-12-23 · feat(panorama): benchmark 100 local cameras with five-sample reuse and resume** Check the local 100-camera report and review unmatched sites before any larger run.

- **2026-12-24 · feat(map): inspect offline street candidates from saved panorama trials** Compare street candidate counts for the local sample and manually check parallel ways and intersections before scaling.

- **2026-12-24 · feat(review): save private per-angle sidewalk notes and optional street sides** Review a small mix of single and multiple street candidates. Check ambiguous sides and independent annotations before increasing the trial.

- **2026-12-24 · feat(review): guide a small street audit and export aggregate agreement metrics** Check the exported summary after a small mix of single and multiple street candidates. Assess omissions before larger runs.

- **2026-12-24 · feat(review): revisit missing street choices without replacing sidewalk judgments** Check the updated aggregate report only if reviewers can identify streets. Keep unidentifiable cases unassigned and assess whether additional context is needed before expanding the sample.

- **2026-12-24 · feat(coverage): audit offline street candidates across a filename-only archive** Next, use coverage strata to propose a bounded, geographically distributed evaluation sample without requiring additional manual votes or starting bulk inference.

- **2026-12-24 · feat(sample): plan a bounded stratified geographic evaluation sample without AI or image reads** Next, inspect the real archive's coordinate-free `RobotReady-sokak-kapsami.json` and `RobotReady-orneklem-plani.json` summaries on Windows, then evaluate representation and errors on a permitted subset while keeping the 100-camera trial as a separate control group.

- **2026-12-24 · feat(sample): audit permitted sample subsets for representation, diversity and file errors** Next, run `Arsiv-Sokak.cmd`, `Arsiv-Orneklem.cmd`, and `Orneklem-Denetle.cmd` on Windows against the real archive to inspect the coordinate-free summaries before deciding on any permitted `--inspect-headers` check or small reference annotation set (parallel streets, intersections, opposite sidewalks).

- **2026-12-24 · feat(lake): verify worker crash recovery, disk relocation and model-version isolation** Next, run the real Windows archive summaries (`Arsiv-Sokak.cmd`, `Arsiv-Orneklem.cmd`, `Orneklem-Denetle.cmd`) when back on Windows, or define the human-verified reference annotation schema for parallel streets, junctions, and opposite sidewalks (roadmap 9.2).

- **2026-12-24 · feat(review): add human-verified reference schema and abstention evaluator for complex streets** Next, run `reference_eval export-notes` / `validate` / `evaluate` on saved local Windows `street-notes-v1.sqlite` reviews when available, or advance offline to roadmap 9.3 (Eskişehir regional OSM pedestrian topology and parallel-edge checks without auto-converting vehicle centerlines) or 9.5 (multi-profile observation replay and route comparison).

- **2026-12-24 · feat(geo): add regional OSM pedestrian merge, topology audit and parallel-edge verification** Next, advance offline to roadmap 9.5 (re-evaluate identical observations across robot profiles with explicit unknown segments, bottlenecks, distance, and estimated energy in route comparisons); when a regional PBF extract and `osmium`/`shapely` are available locally, run `scripts/map_city.py` and `robotready.network_audit` over the expanded Eskişehir extract.

- **2026-12-24 · feat(compare): replay shared observations across robot profiles, compare routes and verify cities uniformly** Next, return to Windows to run `Arsiv-Sokak.cmd`, `Arsiv-Orneklem.cmd`, `Orneklem-Denetle.cmd`, and `reference_eval export-notes` over the real local archive and saved notes, inspect the coordinate-free summaries, and collect field/human-verified evidence before scaling beyond the 100-camera trial.

- **2026-12-24 · chore(release): add route comparison JSON export, city verify launcher, CI gates and Windows playbook** All offline/Linux engineering, verification, packaging, CI parity, and Turkish return-checklist work is complete. Remaining items require Windows hardware, the real local panorama archive, saved `street-notes-v1.sqlite` reviews, or an external regional Geofabrik PBF (`osmium`/`shapely`): follow the 5-step checklist in `docs/LOCAL_START_TR.md` (`Arsiv-Sokak.cmd` → `Arsiv-Orneklem.cmd` → `Orneklem-Denetle.cmd` → `reference_eval export-notes/validate/evaluate` → `Sehir-Dogrula.cmd`).





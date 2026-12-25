# RobotReady — Autonomous Engineering Decisions Log

This file records autonomous architectural, data-governance, and implementation choices made during Milestones M0–M5 so every trade-off remains transparent and auditable.

## M0–M1 Baseline Decisions
- **Pure Python Monolith First:** Implemented `robotready` under `backend/` using Pydantic v2 (`extra="forbid"`), NetworkX (`MultiDiGraph` / `DiGraph`), and `pytest` with zero external API or GPU requirement.
- **Strict Unknown & Uncertainty Contract:** `value=None` iff `status="unknown"` (unknown is never `0`). When a robot threshold intersects a measurement's `uncertainty_interval`, the hard check fails closed as `UNKNOWN` rather than passing optimistically.
- **Hypothetical Profiles & Synthetic Fixture:** `narrow_robot_v1` and `wider_robot_v1` are explicitly tagged `source_type="hypothetical"`; `data/synthetic/synthetic_pedestrian_network.json` is tagged `is_synthetic=True` and isolated from real-world records.

## M2 Decisions (API & Permitted Geo Data)
- **Geodesic Metric Distance:** Use spherical/haversine formula (`R = 6371008.8 m`) over WGS84 `[lon, lat]` coordinates instead of degree arithmetic; reject non-WGS84 explicit CRS tags.
- **No Fabricated Sidewalks or Widths:** OSM `way` elements with road classes (`residential`, `unclassified`, `tertiary`, etc.) without explicit `foot=yes` or `sidewalk=both|left|right|yes` tags preserve `pedestrian_allowed=None` rather than assuming a sidewalk exists. Unmapped physical attributes (`width_m`, `slope_pct`, `step_m`) remain `None` (`null`).
- **Tiny Permitted OSM Micro-Area:** Fetch a tiny `0.001° × 0.0008°` pedestrian plaza bbox in Sultanahmet (`28.9775, 41.0078, 28.9785, 41.0086`) via `api.openstreetmap.org/api/0.6/map.json` with strict `<= 0.005°` side guardrails and `ODbL-1.0` attribution (`© OpenStreetMap contributors (ODbL-1.0)`).

## M3 Decisions (Vision Pipeline)
- **CPU-Compatible Permissive Pretrained Model Selection:** Selected `Xenova/segformer-b0-finetuned-ade-512-512` (`onnx/model_quantized.onnx`, ~4.4 MB, revision `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`, exported from `nvidia/segformer-b0-finetuned-ade-512-512` revision `489d5cd81a0b59fab9b7ea758d3548ebe99677da`). Runs locally on CPU via `onnxruntime` without GPU or large multi-hundred-MB downloads.
- **License Transparency:** `nvidia/segformer-b0-finetuned-ade-512-512` weights carry NVIDIA's non-commercial research license (`license: other` on HuggingFace). Commercial production deployment will require replacing the checkpoint with a commercially licensed model (recorded in ADR-0002).
- **No Monocular Metric Dimensions:** Vision inference translates ADE20K semantic segmentation classes (`sidewalk`, `road`, `stairs`, `person`, `car`, `pole`, `signboard`, `fence`, `earth`, `grass`) into `Evidence(status="estimated")` and qualitative cues only; metric `width_m`, `slope_pct`, and `step_m` remain `None`.
- **Privacy & Upload Safety:** Restrict uploads to JPEG/PNG/WEBP (`<= 5 MB`, `32..4096 px`), process in-memory without persisting raw user images by default.

## M4 Decisions (Local TypeScript Dashboard)
- **Offline-First Local SVG Geometry Renderer:** Built a pure TypeScript + Vite dashboard using an interactive SVG coordinate-projected geometry renderer with zoom/pan, node/segment inspection, keyboard navigation, and dataset/profile switching rather than relying on external map tiles that could break offline or trigger bulk tile policy issues.
- **Pure TypeScript (`NodeNext` ESM) Static Build:** Because the host environment blocks `esbuild` postinstall scripts (`npm install-scripts`), `web/scripts/build.mjs` compiles strict TypeScript (`tsc`) directly into browser-native ES modules (`web/dist/assets/*.js`) with zero runtime bundler dependency.
- **Static Serving via FastAPI:** Compiled TypeScript bundle (`web/dist`) is mounted directly by FastAPI at `/` so one local command serves both UI and `/v1/*` API cleanly.

## M6 Decisions (Calibration, Terrain/Network Adapters & SQLite Store)
- **Scale-Restricted Terrain Adapter:** Enforces `MASTER_PLAN.md` Module 3 by rejecting `regional_raster_dem` for curb step measurements (`step_m`), coarse resolutions (`> 1.0 m`), or short segments (`< 30 m`), requiring `terrestrial_lidar` or `calibrated_inclinometer` observations.
- **Provenance Separation in Adapters:** Both terrain and connectivity adapters reject attaching non-synthetic observations onto `SourceType.SYNTHETIC` segments to preserve synthetic/real separation.
- **Zero-Dependency Local Persistence:** `RobotReadySQLiteStore` uses Python's built-in `sqlite3` (default `:memory:`, configurable via `ROBOTREADY_DB_PATH`) to persist imported GeoJSON datasets and route audit trails without requiring PostGIS/Docker yet.

## M7 Decisions (What-If Remediation, Pareto Alternatives & GIS/Audit Exporters)
- **Non-Mutating What-If Simulations & Honest Unknowns:** `core/whatif.py` evaluates and simulates minimal hypothetical engineering fixes strictly on deep copies (`model_copy(deep=True)`). Missing (`null`) attributes, threshold-crossing uncertainty intervals, and `< 0.60` soft-score coverage are never fabricated or optimistically passed; they remain flagged via `requires_field_measurement=True`.
- **Loop-Free Pareto Trade-Off Enumeration:** `core/pareto.py` uses `nx.shortest_simple_paths` on a mode-filtered `DiGraph` with deterministic `(cost, length_m, -mean_score_or_0, tuple(segment_ids))` tie-breaking and identifies non-dominated Pareto-optimal alternatives minimizing `(length_m, -mean_segment_score_or_0, cost)`.
- **Provenance-Preserving GIS & Audit Exporters:** `providers/geo/exporter.py` emits standard WGS84 GeoJSON `FeatureCollection` payloads and self-contained Markdown engineering audit reports preserving `is_synthetic`, `license_id`, `attribution`, `uncertainty_exposed`, `score_0_100=null` when `coverage_0_1 < 0.60`, and explicit non-operational / safety disclaimers.
- **Audit Isolation & Export Input Guardrails:** Simulated `POST /v1/routes/whatif` runs do not write entries to `sqlite_store` route audits (`GET /v1/audit/routes` remains reserved for `POST /v1/routes`). `GET /v1/export/geojson` and `GET /v1/export/report` reject partial O-D queries and `INVALID_INPUT` node errors with HTTP `400` while exporting valid `NO_PATH` graphs cleanly.

- **2026-12-17 · docs: audit M7 baseline and sequence research milestones** Preserve the monolith and offline graph.

- **2026-12-17 · fix: verify SegFormer assets and report CPU readiness without mock fallback** Verify hashes and initialize once under lock. Separate downloads from report regeneration.

- **2026-12-17 · feat: add relative depth, semantic overlays and labeled CPU benchmark** ADR 0003 documents research rights, operational limits and metric definitions.

- **2026-12-17 · feat: reconcile segment evidence with conservative intervals and policy review** Keep review request-scoped. Use outer interval and explicit conflict veto. Baseline blocks survive. Source declarations do not verify measurements.

- **2026-12-17 · feat: index WGS84 segment envelopes and bound area assessments** Use SQLite RTree, four local snapshots, no new infrastructure. Retain terrain and OSM adapters.

- **2026-12-17 · fix: preserve parallel corridors and expose bottlenecks and energy scenarios** MultiDiGraph for Dijkstra. Split directed arcs for Yen. Pareto front relative to K candidates.

- **2026-12-17 · feat: edit bounded hypothetical robot profiles across routing and assessments** Session-only additions, deny documented claims, no invented turning, payload or clearance constraints.

- **2026-12-17 · feat: connect Studio comparison, sensitivity, simulation and report controls** Use local SVG and on-demand panels. Alternative preview is separate from baseline export.

- **2026-12-17 · test: separate offline and research CI and measure a 10000-edge graph** Explicit research workflow requests both models. Separate cold index time from query and route.

- **2026-12-17 · build: ship a bounded read-only demo and reproducible local research setup** Bound request body before parsing. Public demo disables uploads, profile writes and audits. Images exclude weights.

- **2026-12-17 · fix: retain explicit zero measurements and reject ambiguous direction flags** Prefer present canonical fields, including null and zero, over conflicting aliases.

- **2026-12-17 · feat: apply user-associated vision cautions to temporary evidence-aware routes** Require explicit image association. Obstacles or stairs can veto compatibility, never grant it. Preserve existing blocks.

- **2026-12-17 · feat: add keyboard map navigation and attributed GeoJSON import to Studio** Keep import hidden in read-only demo. Require attribution and license.

- **2026-12-17 · docs: record clean checkout, CPU, browser and container verification** Provide Git history locally, keep remote and main unchanged.

- **2026-12-17 · feat: benchmark a real Monaco pedestrian extract and preserve OSM junctions** Use PBF offline. Retain node metadata and foot-specific direction. Split city ways into adjacent pairs.

- **2026-12-17 · feat: add independent Apache-2.0 YOLOS detector and fixed-camera motion review** No claim of physical motion from a single frame. Preserve nullable evidence and separate detector from research segmentation.

- **2026-12-17 · fix: isolate research weights and report per-provider readiness** Expose available_vision_modes separately from the legacy SegFormer flag. Never silently select simulation.

- **2026-12-17 · fix: keep Studio startup deterministic after importing additional networks** Prefer the explicit synthetic demo ID on initial load to avoid loading arbitrary imported datasets.

- **2026-12-17 · fix: build Studio without npx on Windows and diagnose missing dashboard files** Invoke local TypeScript using process.execPath, stage compilation before replacing dist, and keep health available when UI files are missing.

- **2026-12-17 · feat: handle busy Studio ports and verify local vision inference on Windows** Reserve a loopback socket through startup. Explicit opt-in for downloads, independent offline inference check and visible simulation fallback.

- **2026-12-17 · feat: analyze a single upload with three real vision models and review cues together** Share upload and inference limits. Keep predictions separate, deduplicate labels only and never treat a shared frame as independent measured evidence.

- **2026-12-17 · feat: measure per-class segmentation support and errors on pinned ADE validation data** Keep PyArrow optional. Pin the validation file by digest, ignore void and report undefined denominators as null. No raw images committed.

- **2026-12-17 · feat: show image-plane sidewalk, road and step coverage for each YOLOS box** Use exact normalized rectangle intersections with native argmax cells, without rerunning inference. Exclude grid from serialized responses and keep route constraints independent of these ratios.

- **2026-12-17 · feat: compare sidewalk segmentation on 470 paired ADE frames and publish reproducible Studio results** Retain ADE as the research default. Pin both exports and reference data by digest. No commercial license or cross-city claim. See docs/evaluation/urban.md.

- **2026-12-17 · fix: honor optional surface rating gates across assessments and route simulations** Preserve old profiles with opt-in require_surface_rating. Keep the independent material exclusion and deterministic soft baseline.

- **2026-12-17 · feat: compare one-way route energy with explicit charge and reserve scenarios** Compare Decimal energy values before display rounding, preserve existing candidate order, Pareto front and nominal estimated_wh. Missing capacity or charge means budget unknown.

- **2026-12-17 · feat: preserve hypothetical robot profiles across upgrades and SQLite restarts** Append-only hypothetical profiles avoid changing earlier audit identities. Revalidate on load and reserve built-in IDs.

- **2026-12-17 · perf: index SQLite graph summaries and isolate private networks from public demos** Persist summaries alongside networks. Default public demo uses bundled data only and never opens the private DB path. Exact IDs can be opted in explicitly.

- **2026-12-17 · feat: rank alternative corridors by exposure and export distance trade-offs** Use a nonnegative search penalty before Yen candidate truncation. Preserve default scoring, strict gates, parallel segments and original cost. Add uncertain metres as a Pareto objective only when requested.

- **2026-12-17 · feat: diagnose disconnected, blocked and evidence-limited corridors without changing routes** Use topology reachability then minimize unresolved segments, unresolved gates and length lexicographically. Never include blocked links in an evidence checklist.

- **2026-12-17 · build: package a clean committed Studio dashboard and verify a fresh ZIP offline** Package git archive HEAD and generated dashboard only, with fixed ZIP entries and a checksum sidecar. Verify trusted local releases with isolated model and database settings.

## v0.5 Decisions (Unified Core & OSM Sidewalk Candidate Policy)
- **Lossless Dual-Branch Consolidation:** Adopted `dev/evidence-studio` (`563e244`) as the architectural base (3-provider vision stack, `core/energy.py`, `core/gaps.py`, `core/intelligence.py`, `providers/geo/area.py` + `city.py`, `api/limits.py`, `package_studio.py`) and integrated `main` M8 modules (`core/custom_profiles.py`, `providers/vision/privacy.py`, `POST /v1/datasets/import-osm-bbox`, `/v1/vision/compliance`, `/v1/vision/audit-privacy`, Studio `#osm-bbox-import`) via `integration/v0.5-unified-core` before fast-forwarding `main`.
- **Unmapped OSM `sidewalk=*` Candidate Segments:** Roads tagged `sidewalk=both|left|right|yes` (or `sidewalk:both|left|right` without `foot=no|private|use_sidepath` or `sidewalk=separate`) are now admitted in both `osm_importer.py` and `city.py` PBF filtering as `pedestrian_allowed=None` (`status="unknown"`) candidate segments surfaced by `GET /v1/routes/evidence-gaps`, rather than either dropping whole neighborhoods (`city.py`) or optimistically assuming passability.
- **No Carriageway Width Fabrication:** On road ways (`highway` not in `EXPLICIT_PEDESTRIAN_HIGHWAYS`), generic road `width=*` is ignored and only `sidewalk:width` / `sidewalk:{both,left,right}:width` tags populate `Segment.width_m`.
- **Unified Local-First Profiles & Multi-Provider Compliance:** Kept `POST /v1/profiles` append-only (`status_code=201`, `ROBOTREADY_PUBLIC_DEMO=1` isolated) while accepting minimal `CustomProfileCreateRequest`-compatible payloads alongside full `RobotProfile` payloads. Extended `privacy.py` to inspect both segmentation `detected_classes` and YOLOS `boxes` and report policy-disabled providers accurately via `GET /v1/vision/compliance`.
- **Portable Docker & Single Verify Workflow:** Removed mandatory `--mount=type=secret,id=ca` from `Dockerfile` so standard `docker build .` works locally, and consolidated CI into `.github/workflows/verify.yml` including CLI smoke and Chromium Playwright E2E checks.

- **2026-12-17 · feat(geo): index Eskişehir OSM pilot and package Türkiye overview** Reuse scoring and RTree with bounded city packs. Height is metadata.

- **2026-12-17 · feat(studio): make Türkiye the home map and plan routes on the Eskişehir network** Serve the offline Leaflet map at / and preserve the v0.5 lab at /studio. Filter analytics by edge centre, keep routing on full pack.

- **2026-12-17 · fix(geo): exclude restricted nodes and paved stairs from incompatible routes** Keep surface material in OSM tags and treat steps as stairs. Apply node restrictions only to incident split edges.

- **2026-12-17 · feat(map): surface paved survey corridors and shared paths with Copernicus context** Explicitly pedestrian-designated cycleways qualify for inspection. Keep survey leads separate from scores and DSM separate from slope.

- **2026-12-17 · feat(map): inspect licensed Eskişehir photos and link local vision notes to nearby paths** RTree and point-to-line proximity propose up to ten candidates within 25 m. Local notes require explicit association. Neither notes nor historical detections affect compatibility.

- **2026-12-17 · feat(map): link segment endpoints and midpoint to manual Street View review** Use keyless Maps URLs on user click only. No Google imagery ingestion, evidence writes or score changes.

- **2026-12-18 · docs(foundation): audit map runtime and compare spatial storage and rendering stacks** Keep local SQLite and bounded regional indices.

- **2026-12-18 · feat(lake): inventory authorized snapshots and migrate a private indexed SQLite catalog** Temporary on-disk sidecar index and separate immutable input. SQLite user_version 1.

- **2026-12-18 · feat(lake): checkpoint CPU vision batches and review uncertain regional associations** Content hash cache, one writer per immutable pipeline namespace, conservative parallel and intersection policy.

- **2026-12-18 · feat(studio): browse bounded private camera points and inspect associated observations** Local only opt-in preview, no routing writes. Spatial query capped at 100 locations and one thumbnail per click.

- **2026-12-18 · feat(geo): load named regional partitions and preserve Sazova interior OSM edges** Preserve way adjacency and edge numbering without inventing links. No whole-PBF locations cache.

- **2026-12-18 · feat(lake): bind external sidecars to source snapshots and validate ONNX device selection** Detached permissions require exact source directory. CPU default with opt-in CUDA session verification.

- **2026-12-18 · feat(lake): preflight Turkish image manifests and quarantine conflicting GPS observations** Allowlisted metadata aliases and bounded anonymous diagnostics. Keep existing review for provenance-only changes. Never auto-swap coordinates.

- **2026-12-18 · feat(geo): explain ambiguous camera matches and guard parallel paths and region boundaries** Expand nearby search to cover the full competing-edge margin. Rematch stored poses in batches and preserve manual choices.

- **2026-12-18 · feat(lake): inspect full-sphere panoramas as six independent perspective views** Opt-in equirectangular mode, six overlapping horizon views with relative yaw. Keep automatic geographic assignment off for panoramas.

- **2026-12-18 · feat(lake): audit filename coordinates offline and reconcile opted-in camera positions** Restrict order inference to aggregate diagnostics. Require an explicit order for ingestion and keep position sources separate.

- **2026-12-18 · feat(atlas): add northern Eskişehir OSM pilot and test regional switching** Reuse the verified ODbL crop for a third independent regional pack. No private camera coordinates or images in the repository.

- **2026-12-18 · docs: audit the intelligence pipeline and compare seven navigation projects** No dependency expansion. Use existing CPU providers and separate advisory risk review.

- **2026-12-18 · feat(map): replay stored observations and panorama cues against robot constraints** Pool labels across yaw only as review cues, separate capture from inference time. Mobility labels grant no capability.

- **2026-12-18 · feat(lake): add bounded visual retrieval and opt-in local semantic review** Windowed NumPy kNN, conservative class gate, direct anchors and generic checks only. No CLIP download or external service. Empty queues skip provider startup.

- **2026-12-18 · feat(routes): rank eligible alternatives by evidence deficit or modeled risk** Preserve graph gates, baseline cost and exposure metrics. Minimize cumulative deficits with positive length tie term.

- **2026-12-18 · feat(map): inspect cached detection and segmentation layers with coverage emphasis** Overlays opt in at creation, only under preview and inference authorization. Keep blocked edges visible under coverage styling.

- **2026-12-18 · feat(map): review unlinked sidewalk cues by camera and panorama angle** Only pinned SegFormer class summaries and explicit human observations populate the private index. Preserve view review history, check SHA and filter unlinked cameras before the viewport cap.

- **2026-12-18 · feat(map): preview local filename coverage and nearby camera candidates** Scope versioned coordinate IDs to a completed snapshot. Group only identical positions. Keep candidate bearings and temporal order separate. No image reads or external data services for filename coverage.

- **2026-12-18 · feat(map): show offline regional streets beyond pilot limits and zoom numbered camera clusters** Keep the regional ODbL display cells out of Git. Generate the ZIP from a regional PBF. Only the selected analytic pilot supplies compatibility and routing. External tile loading is opt-in.

- **2026-12-18 · docs: hand off RobotReady architecture, operating procedures and validation gates in Turkish** Use separate private imagery, public regional display cells and source-only handoff artifacts.

- **2026-12-20 · feat(map): measure unique camera coverage and focus the busiest area outside pilots** Use a union of inclusive pilot envelopes for unique positions, independently of street matching. See docs/RESEARCH.md.

- **2026-12-20 · feat(map): compare robot constraints, missing evidence and changed segments on a fixed area** Join current and alternate assessments by segment identity on the same area. No NYC imputation, new models, or safety overrides.

- **2026-12-23 · feat(archive): open completed panorama inventories with one scan and anonymous totals** Reuse temporary spatial inventory with watch 0 for finished downloads. Keep watched launcher for ongoing downloads.

- **2026-12-23 · fix(studio): check complete archive installation and verify snapshot startup in release ZIP** Deliver the complete Studio build with its lake package and offline map. Check required components before invoking Python.

- **2026-12-23 · feat(panorama): preview five authorized local panoramas on the Eskişehir map** Derive six relative views per distinct content hash on one worker. Select a stable bounded sample from pilot filenames. Keep rights, previews and observations on local disk outside the source.

- **2026-12-23 · fix(panorama): decode 16K JPEG trials at reduced resolution and explain failures** Apply native JPEG draft on both inspection and worker reads. Validate original 2:1 dimensions, reduced dimensions and normal Pillow limits. Preserve coordinates and original dimensions.

- **2026-12-23 · feat(panorama): add opt-in CPU SegFormer surface overlays for five local samples** Use a separate CPU-only surface pipeline, with independent permission, explicit license and optional model download. Keep vision cues out of routing.

- **2026-12-23 · feat(panorama): benchmark 100 local cameras with five-sample reuse and resume** Separate 100-sample lake with bounded selection. Reuse validated prior exact results and regenerate geographic association only. Report timing, location counts and process resources.

- **2026-12-24 · feat(map): inspect offline street candidates from saved panorama trials** Read the existing trial and OSM display cells locally. Keep street candidates in memory, separate from pedestrian assignments, model evidence and routes. No re-inference.

- **2026-12-24 · feat(review): save private per-angle sidewalk notes and optional street sides** Explicit local note mode uses separate append-only SQLite storage per trial. A relative yaw never chooses a geographic street side. Keep unknowns and exclude annotations from automatic decisions.

- **2026-12-24 · feat(review): guide a small street audit and export aggregate agreement metrics** Use current saved annotations only. Compare distinct visible distances on multiple-way choices separately from SegFormer cues. Export aggregates only and keep suggested camera IDs local.

- **2026-12-24 · feat(review): revisit missing street choices without replacing sidewalk judgments** Show incomplete street decisions separately from new sample recommendations. Hide distances and sort candidate names alphabetically in this editor. Preserve the original view, decision, note revision and export boundaries.

- **2026-12-24 · feat(coverage): audit offline street candidates across a filename-only archive** Use temporary SQLite in spatial order and a six-cell microgrid cache to prefilter exact 25 m street distances. Count distinct OSM way IDs before viewport clustering. Keep private bounds out of exports and leave routing and evidence unchanged.

- **2026-12-24 · feat(sample): plan a bounded stratified geographic evaluation sample without AI or image reads** Keep `panorama_trial.sample()` untouched for 5/100 trial reuse. Add separate `sample_plan.py` over the existing single-scan index using 8 pilot-union × street-group strata, equal-target water-fill with surplus transfer, 0.01° WGS84 degree cells (not equal area), SHA-256 deterministic cell round-robin and normalized `(lat, lon)` float point heaps independent of row IDs, paths, and `PYTHONHASHSEED`. Keep private `bounds` out of `sample-plan-v1` exports and leave AI queues and routing unchanged.

- **2026-12-24 · feat(sample): audit permitted sample subsets for representation, diversity and file errors** Add optional `exclude_ids` holdout to `sample_plan.select()` and read `panorama_trial.sample(root, 100)` read-only so the 100-camera trial stays an untouched control group. Temporarily toggle `PRAGMA query_only=OFF` strictly around `sample_plan.select()` inside `sample_audit.audit()`. Resolve files deterministically via `SHA-256(relative_path)` in `O(budget)` memory, gate header inspection behind verified `Rights` bound to `source_root`, and emit strictly coordinate-free `sample-audit-v1` summaries separate from any optional local private manifest.

- **2026-12-24 · feat(lake): verify worker crash recovery, disk relocation and model-version isolation** Extract `store.lock(home)` and add `lake/relocate.py` requiring exact permission-scope equality (except `source_root`), unchanged pipeline/model/network hashes, and full SHA-256 verification of indexed files before atomically updating `config.document` and resetting crashed `running` rows. Keep absolute paths out of `relocate` stdout and `events` logs.

- **2026-12-24 · feat(review): add human-verified reference schema and abstention evaluator for complex streets** Add `lake/reference_set.py` (`reference-set-v1` / `reference-eval-v1`), `robotready.reference_eval` CLI, and `verify_package.py` component checks without modifying `spatial.py`, `street_notes.py`, `street_report.py`, or `panorama_trial.sample()`. Strictly isolate `human_verified` from `synthetic_fixture`, lock `chronological_track_inferred=False`, evaluate poses independently in `case_id` order, reject `expected_action="match"` under ambiguity/panoramas/missing heading/missing or `> 10 m` accuracy, and emit strictly allowlisted coordinate-free summaries. Use Pydantic field alias `schema` (`schema_version`) to avoid shadowing warnings, and keep `expected_flags=[]` on exported drafts from `street-notes-v1.sqlite` because `no_nearby_edge` exits `reasons()` early.

- **2026-12-24 · feat(geo): add regional OSM pedestrian merge, topology audit and parallel-edge verification** Centralize `is_pedestrian_or_sidewalk_candidate_way()` in `osm_importer.py` (re-exported by `city.py`) with opt-in `pedestrian_only=False` default to preserve legacy raw-OSM callers. Add `providers/geo/topology.py` (`network-topology-v1`), `robotready.network_audit` CLI, `map_city.py` integrity gate, and `verify_package.py` component checks without modifying committed `data/osm/atlas/*.meta` packs so `pilot_coverage()` unions remain unchanged. Detect both topological multi-edges and spatially parallel corridors (`<= 20 m`, `<= 25°`) while enforcing zero display-road promotion, zero invented bridges, and strict snapshot consistency on multi-pack merges.

- **2026-12-24 · feat(compare): replay shared observations across robot profiles, compare routes and verify cities uniformly** Keep multi-profile route comparison (`core/compare.py`, `route-compare-v1`) pure, deterministic, and separate from `compareSegments()` and `#results`. Allowlist `POST /v1/routes/compare` in `api/limits.py` for read-only public demo mode with the same `max_candidates <= 5` cap as `/v1/routes/alternatives`. Pass optional precomputed `assessments` into `gaps.diagnose()` and add `Region.from_dataset()` so `city_verify` checks raw OSM extracts identically to packaged atlas packs without persisting temporary SQLite files or mutating committed M2 fixtures. Render `#route-profile-compare` with a container-query responsive table (`responsive-table` pattern: sticky headers and stacked cards below `460px`) so mobile 390 px viewports avoid horizontal overflow.

- **2026-12-24 · chore(release): add route comparison JSON export, city verify launcher, CI gates and Windows playbook** Place `#compare-routes-export` inside `#route-profile-compare` so existing `#results button` expectations stay untouched. Validate all `.cmd` launchers and Python modules unconditionally in `verify_package.py` while keeping `--streets` invocation conditional on regional cell presence so source-only CI ZIPs still verify end-to-end. Mirror `network_audit`, `city_verify`, `coverage_browser.py`, and Studio ZIP packaging/verification inside `.github/workflows/verify.yml` and enforce CRLF endings on all root `*.cmd` files via pytest.





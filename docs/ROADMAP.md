# Audit at 190a9c8 and acceptance sequence

Clean Python 3.12.14 lock install (two unpinned transitives), Node 24.22.3 npm ci, typecheck, build and three web tests passed. pytest -q in backend returned 79 passes and two failures in tests/test_vision.py. TestClient returned 200 on health, vision/status, datasets and segments. Synthetic graph, CC0 micro network and ODbL Sultanahmet load. No pixel labels in the repository. M7's 81 passes and installed weights refer to a prior machine.

1. Restore real CPU smoke. Git ignores models and samples. No deployment manifest, remote runtime URL or logs available to establish production cause. SegFormer checks existence and runtime import only, exposes server path, UI auto-selects mock. API imports Pillow and NumPy even without vision extras. Setup couples inference assets to five downloads and rewrites tracked history. Separate provisioning, check integrity, expose actionable status, require explicit simulation.
2. Compare model rights, add overlays and mask metrics. Separate capture time from inference. Preserve unknown dimensions and research-only license.
3. Add evidence reconciliation alongside score.py. Test conflicts, missing evidence, uncertainty and policy sensitivity. Existing calibration is offline.
4. Avoid loading every dataset on each lookup. Validate bbox queries, index segments, measure before PostGIS. Preserve terrain restrictions and OSM attribution.
5. route.py and pareto.py duplicate eligibility and discard parallel arcs. Preserve alternatives and quantify uncertainty and energy assumptions. Bound K. Pareto is candidate-relative.
6. Extend profiles and connect M6/M7 to existing SVG dashboard. Test through HTTP and browser. Vite is unused by production build.
7. CI and local deployment. Async upload runs CPU work on event loop, multipart may spool before size checks, import and audit have no authentication, SQLite defaults to process memory. Limit requests, isolate public demo, avoid raw image logs. No field or commercial validation implied.

## Verification at 1a71e92

- Linux, Python 3.12.14, Node 24.22.3. Local real ONNX assets installed. REAL_VISION=1 pytest -q returned 93 passed. Clean git archive with web built and no optional assets returned 91 passed, two explicitly skipped. Both emitted FastAPI/Starlette deprecations. npm ci, typecheck, build, three contract tests and Chromium local flows passed, including a second run without weights.
- Browser coverage includes profile creation, matrix, map zoom, imported CC0 example, sensitivity, route and no-path, alternatives, what-if, history, downloads and mobile width. Research run also checks both image responses and temporary review. Browser fixtures test application plumbing only. No real geolocation can be inferred from sample images.
- Non-root read-only Docker image 4953faf02630 served /, /health and /v1/vision/status with HTTP 200. No weights included by design. No remote deployment or remote CI run.
- Next research gate requires commercially cleared segmentation weights and representative licensed pedestrian labels for curb, crossing, pavement defects, motion and usable area. Validate calibration and false exclusions before expanding beyond user-associated scenarios. Single images cannot establish motion.
- Next engineering gates are topology and memory tests on licensed city extracts, multi-user persistence and authentication, session profile lifecycle, and turning envelopes with reliable junction geometry. Current area index is bounded but graph construction, matrix and full map rendering remain in memory. The graph benchmark is a synthetic chain. The energy input is a scenario parameter. No manufacturer or field certification.

## Unified Urban Robotics Intelligence Platform Roadmap (v0.5–v1.0)

- **[x] v0.5 — Unified Core:** Lossless consolidation of `dev/evidence-studio` (31 commits) and `main` M8 into a single `main` codebase (`integration/v0.5-unified-core` gate): OSM `sidewalk=*` unmapped road candidate policy (`pedestrian_allowed=None`, carriageway `width` never copied as sidewalk width), live OSM micro-bbox API & Studio form (`POST /v1/datasets/import-osm-bbox`), multi-provider KVKK & license compliance endpoints (`GET /v1/vision/compliance`, `POST /v1/vision/audit-privacy`), portable `Dockerfile`, and unified CI (`.github/workflows/verify.yml`).
- **[ ] v0.6 — AI Intelligence:** Commercially licensed multi-model CV weights, calibrated evidence fusion, and bulk field-survey observation ingestion/validation schemas (no physical fieldwork yet).
- **[ ] v0.7 — Physics Engine:** Grade-, mass-, and payload-aware energy envelope, turning radius / ground clearance checks, and junction / crossing / kerb node geometry constraints.
- **[ ] v0.8 — Urban Intelligence:** City-scale sidewalk & evidence-gap analytics, batch OSM/PBF + survey reconciliation workflows, and automated quality/calibration reporting.
- **[ ] v0.9 — RobotReady Studio:** Interactive MapLibre GL / high-scale vector Studio frontend for city networks without browser SVG bottlenecks.
- **[ ] v1.0 — Validated Platform:** Multi-user persistence, role-based auth/governance, real field ground-truth validation campaign, and production SLAs.

## Foundation follow-up in priority order
1. Review a redacted metadata sample and permissions. Repeat the 100-image gate on a representative authorized snapshot before larger runs. Label ambiguous, junction, parallel and unmatched cases independently. Report false-association rate and abstention by region.
2. Repeat the tmpfs 100k process recovery test on a sufficiently large private disk. Measure disk write amplification, memory under large camera decodes, restart cost and viewport latency. Do not extrapolate from generated PNGs.
3. Add cross-partition node stitching, validate turn and curb restrictions and pedestrian polygon connectivity before inter-region routes. Benchmark MVT + PMTiles against existing canvas response budgets.
4. Evaluate regional observations with survey references before changing compatibility policy. Require calibrated metric evidence for clearance. Benchmark CUDA only on a compatible host.

## Intelligence branch
Follow the [audit and acceptance order](ARCHITECTURE.md). Validate single-analysis profile replay first, then bounded semantic review, then compare against labeled local imagery. Preserve independent evidence before changing graph costs.

### Next acceptance gates after the prototype

1. Verify actual permissions, filename order, projection, duplicate fraction, timestamps and region coverage on an authorized 100-image snapshot. Audit unmatched streets against independently annotated sidewalk sides. Do not substitute a vehicle centerline.
2. Measure precision/recall, false passable and abstention by terrain, corridor and profile against independent labels. Compare the current descriptor with a licensed frozen encoder on identical held-out sequences. No default VLM or similarity threshold change without benefit.
3. Separate visual result identity from region-specific indexing before multi-pack ingestion. Benchmark incremental resume and cache maintenance at 1000 and 10000 panoramas. Check memory budgets per worker and storage amplification before 100000. Current synthetic recovery is a software test only.

### From camera cues to geometry

The private unlinked layer is a queue for image inspection. Before emitting any sidewalk polyline, collect authorized direction metadata, establish pose and scale, align overlapping views, distinguish opposite sides and compare position errors with independent references. Keep missing geometry and uncertain direction explicit. Test for duplicate observations across repeated trips and neighboring packs. Never count these camera pins as mapped sidewalk length.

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

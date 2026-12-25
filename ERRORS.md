# RobotReady — Error & Resolution Log

This file tracks runtime, tooling, network, or test issues encountered during autonomous execution (up to 3 resolution attempts per issue).

- **2026-12-16 (M2 — Manifest Test Update):**
  - *Error:* `tests/test_synthetic_fixture.py::test_data_manifest_records_synthetic_only_status` failed with `assert True is False` after M2 imported real ODbL-1.0 OSM data and flipped `real_data_imported: true` in `data/manifests/data_manifest.json`.
  - *Resolution (Attempt 1):* Updated the manifest test (`test_data_manifest_records_synthetic_separation_and_provenance`) to verify that `synthetic_urban_grid_v0_1` preserves `is_synthetic=true` and `dataset_mode="synthetic"` while imported OSM data carries `is_synthetic=false` and `license_id="ODbL-1.0"`. Resolved; `41 passed`.

- **2026-12-16 (M3 — Wikimedia Commons API 403):**
  - *Error:* `https://commons.wikimedia.org/w/api.php` returned HTTP `403` (Wikimedia robot user-agent policy) when querying sample pedestrian images.
  - *Resolution (Attempt 1):* Switched to HuggingFace's provenance-audited public fixture repositories (`hf-internal-testing/fixtures_image_utils` `PROVENANCE.md` GREEN-licensed assets + `hf-internal-testing/fixtures_ade20k` validation fixtures), recording exact URLs and licenses in `data/manifests/vision_manifest.json`. Resolved.

- **2026-12-16 (M4 — `esbuild` Postinstall Blocked by npm Policy):**
  - *Error:* `npm install` warned `esbuild@0.25.12` postinstall script was blocked by host `allowScripts` configuration.
  - *Resolution (Attempt 1):* Configured `web/tsconfig.json` with `"module": "NodeNext"` and created `web/scripts/build.mjs` to emit native browser ES modules via `tsc` directly and copy `index.html`/`styles.css` into `web/dist/`. Verified via `npm run typecheck && npm run build && npm test` (`3 passed, 0 failed`). Resolved.

- **2026-12-17 · docs: audit M7 baseline and sequence research milestones** Both real tests require ignored assets. No live deployment URL.

- **2026-12-17 · fix: verify SegFormer assets and report CPU readiness without mock fallback** Missing weights reproduced. No host paths in diagnostics.

- **2026-12-17 · feat: add relative depth, semantic overlays and labeled CPU benchmark** No calibrated depth or city ground truth. Leave dimensions null.

- **2026-12-17 · feat: reconcile segment evidence with conservative intervals and policy review** No independent survey data. Sensitivity refers to baseline policy.

- **2026-12-17 · feat: index WGS84 segment envelopes and bound area assessments** Bounding envelopes may include non-intersecting lines. Use a single writer and worker.

- **2026-12-17 · fix: preserve parallel corridors and expose bottlenecks and energy scenarios** Old tie test expected a discarded arc. Updated to require all three equal-cost paths.

- **2026-12-17 · feat: edit bounded hypothetical robot profiles across routing and assessments** Profiles expire on process restart. No manufacturer verification.

- **2026-12-17 · feat: connect Studio comparison, sensitivity, simulation and report controls** Removed language implying strict mode verifies physical conditions.

- **2026-12-17 · test: separate offline and research CI and measure a 10000-edge graph** Two deprecation warnings in FastAPI telemetry and Starlette TestClient. Chain is not a city workload.

- **2026-12-17 · build: ship a bounded read-only demo and reproducible local research setup** Container required build-only CA, reduced VFS layers and readable bundled code. Verified after fixes.

- **2026-12-17 · fix: retain explicit zero measurements and reject ambiguous direction flags** Falsy fallback erased level surfaces. String false had implied verification.

- **2026-12-17 · feat: apply user-associated vision cautions to temporary evidence-aware routes** Location is user asserted. Off-path objects may cause conservative exclusions. Malformed coordinate pairs now return 400.

- **2026-12-17 · feat: add keyboard map navigation and attributed GeoJSON import to Studio** Browser selector originally opened first disclosure after import panel was added. Scoped test to profile editor.

- **2026-12-17 · docs: record clean checkout, CPU, browser and container verification** Docker VFS exhausted disk during rebuild. Cleared task build cache, then verified final image.

- **2026-12-17 · feat: benchmark a real Monaco pedestrian extract and preserve OSM junctions** Skipped incomplete ways instead of bridging missing nodes. No strict path, only unverified exploration.

- **2026-12-17 · feat: add independent Apache-2.0 YOLOS detector and fixed-camera motion review** Model confidence is uncalibrated. Fixed-camera matching can fail on camera movement or ambiguity.

- **2026-12-17 · fix: isolate research weights and report per-provider readiness** HTTP 403 from tunnel and Chrome prevented hosted diagnosis. GitHub integration denied write requests. No remote changes.

- **2026-12-17 · fix: keep Studio startup deterministic after importing additional networks** Repeat browser test initially found 3 segments instead of 11 after a previous import. Corrected initial selection.

- **2026-12-17 · fix: build Studio without npx on Windows and diagnose missing dashboard files** Windows spawnSync npx ENOENT left an empty assets folder, causing GET / to raise FileNotFoundError. Incomplete builds now return actionable HTTP 503.

- **2026-12-17 · feat: handle busy Studio ports and verify local vision inference on Windows** WinError 10048 left users on a stale server. Added OS-assigned fallback port and regression tests for exclusive Windows binds. Prior tunnel still returns 403 here.

- **2026-12-17 · feat: analyze a single upload with three real vision models and review cues together** Missing or disabled providers no longer prevent combined review of available models. All unavailable yields 503. No native Windows test or accuracy claim.

- **2026-12-17 · feat: measure per-class segmentation support and errors on pinned ADE validation data** Original fixtures lack sidewalk labels. Ten-row sample includes those fixtures. Avoid double counting and treating overall pixel accuracy as sidewalk performance.

- **2026-12-17 · feat: show image-plane sidewalk, road and step coverage for each YOLOS box** Distinguish absent model data from zero boxes and zero overlap. Differentiate roads, steps and sidewalks in overlays to reduce misleading interpretations.

- **2026-12-17 · feat: compare sidewalk segmentation on 470 paired ADE frames and publish reproducible Studio results** The original single positive image could not characterize sidewalk performance. Larger sample changes the estimate, not the weights. Results apply only to the selected ADE domain.

- **2026-12-17 · fix: honor optional surface rating gates across assessments and route simulations** The profile minimum previously only informed hypothetical resurfacing. Added below-bound, equality, missing, interval and route regressions.

- **2026-12-17 · feat: compare one-way route energy with explicit charge and reserve scenarios** Battery capacity previously had no effect on the alternatives panel. Added missing data, exact boundary, over-budget and invalid request tests.

- **2026-12-17 · feat: preserve hypothetical robot profiles across upgrades and SQLite restarts** Custom profiles were lost on server restart even with a configured database. Old sessions cannot be recovered without a prior export.

- **2026-12-17 · perf: index SQLite graph summaries and isolate private networks from public demos** Listing graphs decoded all stored networks. Public read-only access could still expose imported datasets. New catalog and access checks fix both.

- **2026-12-17 · feat: rank alternative corridors by exposure and export distance trade-offs** Boolean uncertainty obscured length of affected corridor. A single ambiguous metre now contributes at most once. Exploration by distance can prioritize a shortcut with missing data and is explicitly marked.

- **2026-12-17 · feat: diagnose disconnected, blocked and evidence-limited corridors without changing routes** No path previously conflated disconnected topology, blocked links and missing evidence. Verified separate results and retained no_path.

- **2026-12-17 · build: package a clean committed Studio dashboard and verify a fresh ZIP offline** Past release helpers lived outside Git. Added tracked build and smoke scripts. Python and weights remain external.

- **2026-12-17 · feat(geo): index Eskişehir OSM pilot and package Türkiye overview** No strict paths on this extract. Baseline profiles each exclude 48 edges and leave 2663 unknown.

- **2026-12-17 · feat(studio): make Türkiye the home map and plan routes on the Eskişehir network** Updated old root contract and Windows stale build detection. Reframed alternatives to keep both endpoints visible next to the route panel.

- **2026-12-17 · fix(geo): exclude restricted nodes and paved stairs from incompatible routes** Audit found one paved stairway and 12 extra access exclusions. Regression covers remote edges of the same way.

- **2026-12-17 · feat(map): surface paved survey corridors and shared paths with Copernicus context** Original filter missed 128 shared edges. Neighbourhood elevation includes buildings and cannot resolve curbs.

- **2026-12-17 · feat(map): inspect licensed Eskişehir photos and link local vision notes to nearby paths** Remote thumbnails failed browser TLS validation. Package the licensed originals of the analysed thumbnails and verify hashes. Corrected the GPS fixture location after the initial test returned zero hits.

- **2026-12-17 · feat(map): link segment endpoints and midpoint to manual Street View review** Nearest panorama can be indoors or on another street. Check capture date and location before interpreting the scene. No coverage inferred from link availability.

- **2026-12-18 · docs(foundation): audit map runtime and compare spatial storage and rendering stacks** No mounted authorized user archive identified. Test only with controlled fixtures.

- **2026-12-18 · feat(lake): inventory authorized snapshots and migrate a private indexed SQLite catalog** Unsupported formats recorded as failures. No original files written.

- **2026-12-18 · feat(lake): checkpoint CPU vision batches and review uncertain regional associations** Nine real photos lacked sufficient pose information for automatic association. No routing claims.

- **2026-12-18 · feat(studio): browse bounded private camera points and inspect associated observations** Phone test exposed hidden filters after opening. Close the old panel before showing filters.

- **2026-12-18 · feat(geo): load named regional partitions and preserve Sazova interior OSM edges** Corrected test to check absent width as null. Edges across partitions are still excluded.

- **2026-12-18 · feat(lake): bind external sidecars to source snapshots and validate ONNX device selection** CUDA provider absent, no GPU performance claim. About 616 MiB free, skipped 100k full derivative stress test.

- **2026-12-18 · feat(lake): preflight Turkish image manifests and quarantine conflicting GPS observations** Previously manifest coordinates overrode inconsistent EXIF. Conflicts now retain both sources with no active location. Re-scan prior imports.

- **2026-12-18 · feat(geo): explain ambiguous camera matches and guard parallel paths and region boundaries** A second parallel path at 29 m could escape the former 25 m search. Added a regression probe. Replaced an invalid viewport timing during cleanup with isolated fixtures.

- **2026-12-18 · feat(lake): inspect full-sphere panoramas as six independent perspective views** Synthetic seam test corrected for interpolation. No verified third-party rights or original sample files in workspace. No private imagery ingested.

- **2026-12-18 · feat(lake): audit filename coordinates offline and reconcile opted-in camera positions** Inline previews lacked original filenames. Reject incompatible pairs and suppress disputed camera locations pending review.

- **2026-12-18 · feat(atlas): add northern Eskişehir OSM pilot and test regional switching** The central pack omits northern streets. Even inside the new window, streets can lack eligible pedestrian edges.

- **2026-12-18 · docs: audit the intelligence pipeline and compare seven navigation projects** No verified CATNAV implementation link. No private archive or surveyed truth.

- **2026-12-18 · feat(map): replay stored observations and panorama cues against robot constraints** Per-view cues were omitted from segment summaries. Temporary manual links in tests exercise UI, not surveyed correspondence.

- **2026-12-18 · feat(lake): add bounded visual retrieval and opt-in local semantic review** Do not extrapolate the synthetic stub savings. Corpus had no reuse hits. Live VLM inference and million-scale retrieval remain unverified.

- **2026-12-18 · feat(routes): rank eligible alternatives by evidence deficit or modeled risk** When all arcs are unverified both rankings can reduce to distance. Never imply a validated safer route.

- **2026-12-18 · feat(map): inspect cached detection and segmentation layers with coverage emphasis** No verified private archive, live VLM benchmark or physical ground truth. Do not project tiny synthetic timings to full-resolution panoramas.

- **2026-12-18 · feat(map): review unlinked sidewalk cues by camera and panorama angle** Legacy lakes need a bounded sidewalks backfill. No private images processed. Unlinked cues do not establish a missing sidewalk, clearance or traversability.

- **2026-12-18 · feat(map): preview local filename coverage and nearby camera candidates** The first direct pin test timed out on exact RGB comparison. Allow small canvas rounding differences and assert the inspector opens. Native Windows picker and actual archive traversal remain untested. Dense windows can omit neighbors.

- **2026-12-18 · feat(map): show offline regional streets beyond pilot limits and zoom numbered camera clusters** The former backdrop left the map blank outside a pilot. Restored the selected-area label after a regression. Offline tests switch zoom to bypass cached raster images. No live tile SLA, Windows shell test or city-wide routing claim.

- **2026-12-18 · docs: hand off RobotReady architecture, operating procedures and validation gates in Turkish** Generated street cells are outside Git. A fresh clone needs the public crop or prebuilt ZIP for the region. Native Windows smoke test is pending.

- **2026-12-20 · feat(map): measure unique camera coverage and focus the busiest area outside pilots** Scoped the file access test to the image tree so public pilot metadata can be read. Camera clustering does not measure audited sidewalk length.

- **2026-12-20 · feat(map): compare robot constraints, missing evidence and changed segments on a fixed area** Both default profiles have 61 blocked and 2778 unknown in the center. No change in label cannot establish equal capability. Weight license metadata unresolved for Tile2Net.

- **2026-12-23 · feat(archive): open completed panorama inventories with one scan and anonymous totals** No access to user HDD. Filenames cannot verify download integrity or physical traversability.

- **2026-12-23 · fix(studio): check complete archive installation and verify snapshot startup in release ZIP** The standalone two-file patch failed with ModuleNotFoundError on Windows. Use the full Studio ZIP. Native Windows folder dialog remains untested here.

- **2026-12-23 · feat(panorama): preview five authorized local panoramas on the Eskişehir map** Native Windows dialogs and the real archive are untested. 8K JPEG needed scaled decoding before the ordinary 32 MP guard. Location conflicts and malformed inputs remain excluded.

- **2026-12-23 · fix(panorama): decode 16K JPEG trials at reduced resolution and explain failures** The old 64 MP guard rejected a 134217728 pixel input. Pixel count alone does not confirm file type or integrity. No access to the user archive.

- **2026-12-23 · feat(panorama): add opt-in CPU SegFormer surface overlays for five local samples** User-supplied panoramas and native Windows prompts not tested locally. No accuracy claim. Research-only SegFormer weights excluded from the ZIP.

- **2026-12-23 · feat(panorama): benchmark 100 local cameras with five-sample reuse and resume** No local user data or native Windows prompts tested. Unmatched cameras do not prove absence of sidewalks. Full source selection and validation reruns on resume.

- **2026-12-24 · feat(map): inspect offline street candidates from saved panorama trials** A missing pedestrian candidate can reflect limited map coverage. Five supplied coordinates had multiple display ways within 25 m. No confirmed matches or Windows shell validation.

- **2026-12-24 · feat(review): save private per-angle sidewalk notes and optional street sides** Camera coverage is not match accuracy. Native Windows launcher and real user annotations not exercised here. Existing sessions stay read-only unless the notes launcher is selected.

- **2026-12-24 · feat(review): guide a small street audit and export aggregate agreement metrics** No independent ground truth or measured local agreement. The queue is purposive and views can overlap. An empty comparison has a null ratio. Native Windows prompts not validated here.

- **2026-12-24 · feat(review): revisit missing street choices without replacing sidewalk judgments** The exported summary contains no camera identifiers. Follow-up links require the original local trial. Agreement with limited manual notes is not independent model validation. Native Windows dialogs not exercised here.

- **2026-12-24 · feat(coverage): audit offline street candidates across a filename-only archive** Unavailable or malformed detail cells take priority over partial results. Synthetic tests establish parity only. No access to the Windows archive or physical ground truth. Street proximity cannot identify a sidewalk or a robot route.

- **2026-12-24 · feat(sample): plan a bounded stratified geographic evaluation sample without AI or image reads** Linux benchmarks used synthetic filenames and synthetic street cells because the regional OSM PBF/cell pack is absent from Git. Real archive distribution, Windows HDD latency, native Windows folder picker, image integrity, and physical sidewalk ground truth were not tested. Degree cells (0.01°) are not equal-area square metres, and oversampled strata must not be projected directly to city-wide ratios. Pre-existing `TEST_PANORAMA=1` `#report button` selector collision in `web/tests/lake_browser.py` line 111 was fixed and both standard and panorama browser runs passed.

- **2026-12-24 · feat(sample): audit permitted sample subsets for representation, diversity and file errors** Verified on Linux with synthetic filenames, synthetic street cells, and generated test images only. No real Windows archive, regional OSM street cell pack, or field ground truth was available. `panorama_trial` control-group lookup applies only to `lat-lon` ordering. Header inspection flags format/size/orientation/EXIF-conflict counts only; it does not prove equirectangular projection, timestamp accuracy, or sidewalk passability.

- **2026-12-24 · feat(lake): verify worker crash recovery, disk relocation and model-version isolation** Tested on Linux (`fcntl.flock`) with synthetic 2:1 panoramas and `mode="off"`. Windows `msvcrt.locking` drive-letter moves, real HDD power-loss durability, and full 1,000-image real inference runs remain unverified on Windows hardware. Model-version tests patched `worker.MODEL_REVISION` rather than downloading second weights.

- **2026-12-24 · feat(review): add human-verified reference schema and abstention evaluator for complex streets** Verified offline on Linux with synthetic geometry fixtures, synthetic `street-notes-v1.sqlite` trials, and synthetic poses on `osm_city_eskisehir` only. No real human-verified Windows annotations, physical field survey labels, or regional OSM street cell packs exist in this VM. Draft category assignment (`single_street` vs `parallel_streets` from 25 m street count) is provisional and requires manual review for intersections and opposite sidewalks. Subprocess CLI tests in `test_reference_set.py` initially failed with `ModuleNotFoundError` when invoked from repo root and were fixed to run with `cwd=backend` matching project CLI conventions.

- **2026-12-24 · fix(test): assert mid-run corruption isolation by filename rather than scan order** `test_mid_run_backup_and_single_corrupt_file_isolation` previously assumed `ORDER BY id` matched sorted filenames across `os.scandir` filesystems (caught by CI run `51646413717`); updated to assert by `path`.

- **2026-12-24 · feat(geo): add regional OSM pedestrian merge, topology audit and parallel-edge verification** Regional Geofabrik PBF extract and optional `osmium`/`shapely` packages are absent from this VM, so regional merging was exercised on the three committed Eskişehir pilot extracts (4,366 nodes, 4,413 segments) and synthetic multi-pack fixtures. All 4,348 non-blocked regional edges remain `unknown` (`compatible=0`). Initial `network_audit.py` draft referenced `topo['isolated_nodes']` instead of `integ['isolated_nodes']`, and initial test fixtures used raw float ratings / `MANUAL_SURVEY` / 139 instead of 140 raw shared OSM nodes (`OSM_N_2228926200` is present in both raw JSON files); all were fixed and re-verified.

- **2026-12-24 · feat(compare): replay shared observations across robot profiles, compare routes and verify cities uniformly** `test_api_routes_compare_local_and_public_demo` initially returned `403` under `ROBOTREADY_PUBLIC_DEMO=1` because `POST /v1/routes/compare` was missing from `RequestLimits` allowlist in `backend/robotready/api/limits.py`; added and re-verified. `web/tests/coverage_browser.py` (`sample_budget=3`) hit a deterministic async race where `page.check("#sample-only")` ran before `#inventory-fit`'s `refresh(true)` settled and issued `sampled=true` over the narrow pre-fit single-street bbox (`1` point instead of `3`); fixed by awaiting the `street=all` response, mobile `#filters` collapse, and `#street-summary` full count (`expected_unique görünür`). All real OSM extracts remain `unknown` (`strict_found=0`, identical exploratory paths for both default profiles, `routing_verified=false`, `ground_truth_for_city=false`). Legacy `data/osm/sultanahmet_pedestrian_dataset.json` (pre-filter M2 fixture) was left untouched; raw `data/osm/sultanahmet_micro_osm.json` was verified instead. Native Windows launchers, real archive summaries, and human-verified field measurements remain pending.

- **2026-12-24 · chore(release): add route comparison JSON export, city verify launcher, CI gates and Windows playbook** All Linux offline checks, CI workflow parity, CRLF launcher hygiene, `#compare-routes-export` download, and clean Studio ZIP checks passed. `Sehir-Dogrula.cmd` and the earlier `.cmd` launchers were validated for CRLF endings and component references only; native Windows CMD double-click execution, real HDD archive scans, local `street-notes-v1.sqlite` annotations, regional PBF/`osmium`/`shapely` expansion, optional ONNX weights (7 skipped backend tests), and physical sidewalk ground truth remain unverified outside the user's Windows environment.

- **2026-12-24 · fix(web): bind mobile filter toggle handlers before async atlas fetch in map init** CI run `51739833981` (`coverage_browser.py`, `w=390`) timed out clicking `#inventory-fit` because `init()` called `filters(!mobile())` (making `#show` visible immediately on `< 760px`) before `await Promise.all([tr.json, /v1/map/cities, fetchProfiles()])`, while `$("show").onclick` / `$("hide").onclick` were bound only after the fetch completed. Moved both handlers right after `filters(!mobile())` so early mobile taps are never dropped.







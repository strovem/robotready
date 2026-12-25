# Intelligence prototype evaluation

Run from the repository root after installing the existing API and optional ONNX dependencies and authorized research weights.

    python scripts/benchmark_semantic.py
    cd backend
    python -m pytest -q tests/test_semantic.py tests/test_replay.py tests/test_lake.py tests/test_panorama.py

For a Playwright environment with Chromium, from repo root after building web run REAL_VISION=1 python web/tests/lake_browser.py on Linux. CHROMIUM can point to a browser binary and BACKEND_PYTHON can select a separate backend interpreter. TEST_PANORAMA=1 without REAL_VISION uses generated input.

## One Linux CPU run

Nine licensed Eskişehir Commons thumbnails (see web/src/atlas/commons/CREDITS.md), one worker, batch 3, YOLOS Tiny, relative depth and research SegFormer. Generated lake, no user photographs. No local language model. Timing includes provider initialization in the worker. Inventory excluded. This tiny sample does not represent a vehicle panorama archive.

| Stage | Result |
|---|---|
| Initial CPU worker | 20.71961 s, 9 jobs (2.30 s/job) |
| Completed queue re-entry | 0.00010 s, zero new jobs |
| Descriptor pass without sharing | 0.02501 s |
| New descriptor namespace with sharing | 0.02571 s, 0 hits, 9 misses |
| Re-enter same namespace | 0.00178 s, 0 processed |
| Peak process RSS | 973108 KiB on Linux |
| Lake after closing writer | 2463673 bytes including two retrieval namespaces |
| Association | 9 ambiguous, no automatic segment assignments |

Re-entry tests durable job skipping, not throughput of new images. No evidence of an inference speedup from visual similarity on this sample. A test double on three similar synthetic images made one request versus three without sharing. This verifies control flow only. The browser test uses one provisional candidate link and simulated obstruction cue in a temporary database to exercise profile replay. No camera position or cue is ground truth.

No actual VLM reduction, GPU metrics, detection precision/recall, IoU, false passable rate, street matching accuracy or city readiness inferred here. Before deployment, stratify by street, sequence, lighting, damaged surfaces, ramps, steps, occlusions and parked vehicles. Hold out entire corridors and independently annotate obstacle masks, sidewalk sides, dates and measured clearances. Report abstentions and false passable counts separately by profile. Require the same hard vetoes with and without retrieval and compare VLM calls on the same sample order. Validate at 100, 1000 and 10000 licensed frames before considering a larger job.

## Interruption exercise

Run python scripts/benchmark_lake.py --count 1000 and repeat with --count 10000. Generated 80×60 images, local CPU, no inference. Each subprocess exited deliberately after committing 32 images and claiming the next batch. The parent verified exactly 32 completed before recovery, then 968 and 9968 remaining jobs respectively. No real archive was used.

| Files | Scan s | Worker and recovery s | Parent peak MiB | Derived bytes | Segment sample query mean ms |
|---|---:|---:|---:|---:|---:|
| 1000 | 0.80 | 3.15 | 68.29 | 3122412 | 0.47 |
| 10000 | 6.29 | 22.35 | 71.94 | 30798168 | 0.34 |

These were separate runs under concurrent test load, not a controlled scaling curve. The query benchmark temporarily sets a fixture segment and rolls back. Every generated pose was ambiguous. These times exclude semantic retrieval and do not estimate panorama throughput. No Windows or macOS performance claims.

## Display exercise

With REAL_VISION=1 the private Chromium test creates a temporary authorized lake with --overlays. It uses the same nine Commons pictures, opens a stored mask and a detection preview at 1440 and 390 px, checks each differs from the original preview and exercises a desktop profile change. The segmentation colors and detector scores are estimates. A separate generated spherical chart test checks six pairs of cached overlays and byte-for-byte source preservation.

### Unlinked sidewalk layer

The same REAL_VISION=1 private browser test indexed 9 of 9 licensed Commons photographs. Before the disposable test association, 5 camera records contained a SegFormer sidewalk cue and all 5 appeared in the unlinked pilot layer. These were ordinary photographs, not the user's panoramas. The images have no verified sidewalk annotations. Neither the count nor the uncalibrated scores measure accuracy, geographic coverage or missing OSM geometry. At widths 1440 and 390 the browser opened the filtered list, inspected a model cue, returned to the full list and compared the stored overlays.

The synthetic panorama test separately added a visible cue at relative yaw 180° with inference disabled. Tests in backend/tests/test_sidewalks.py exercise a 105-camera fixture with repeated SHA values, missing and partially populated indexes, cross-boundary data, later candidates beyond the normal 100-point cap, corrections on individual views, SHA changes and revocation of the rights file. Review leaves matches and inference results unchanged.

### Filename inventory benchmark

From the repository root with the backend environment active, run `python scripts/benchmark_inventory.py --count 179686` and repeat with `--count 1000000`. Single runs in Linux, Python 3.12.14, SQLite 3.53.1. Generated paths form a regular grid of distinct positions, 500 columns. Build includes generating paths, parsing names, temporary SQLite storage and index creation. No directory walking, actual images, model inference, HTTP or browser rendering is timed.

| Synthetic names | Build s | Overview ms | 99-point window ms | Mean neighbor lookup ms | Process peak RSS KiB |
|---:|---:|---:|---:|---:|---:|
| 179686 | 4.508 | 215.97 | 0.21 | 0.107 | 45452 |
| 1000000 | 27.521 | 1377.15 | 0.24 | 0.256 | 45524 |

The neighbor average uses the first 100 IDs and 35 metres. RSS includes the Python process and excludes system filesystem cache. Watch mode may hold two temporary indexes during a rebuild. Full-area grouping cost increases with visible positions. Test real directory traversal and drive latency on the target device before choosing the refresh interval.

Run `pytest -q tests/test_coverage.py` from backend for privacy, invalid names, clipping, dense results, repeated coordinates, version checks, drive loss and retry. After building web, run `python web/tests/coverage_browser.py` from the root with Playwright and Chromium. Set BACKEND_PYTHON and CHROMIUM to override executable paths. The browser test used empty synthetic files at widths 1440 and 390. It checks counts, clicking rendered map pins, list navigation, radius changes, selecting another candidate and hiding the layer. It does not exercise a native Windows folder picker.

### Filename street audit

From the project root with backend dependencies and the offline regional layer installed, run the following commands.

```sh
python scripts/benchmark_inventory.py --count 41527 --streets web/dist/assets/atlas/streets
python scripts/benchmark_inventory.py --count 179686 --streets web/dist/assets/atlas/streets
```

One Linux run with Python 3.12 and the OSM pack from source SHA-256 `c8748ee0b492a1f57f7726f4fd572b9b12a9c1a790ce16dff5c68490b7fdd644`. Generated regular grids of unique names near Eskişehir, no images and no filesystem walk of an archive.

| Synthetic names | Inventory + audit | Overview query | Peak process RSS | Reference group checks |
| ---: | ---: | ---: | ---: | ---: |
| 41,527 | 2.318 s | 40.63 ms | 58,856 KiB | 100/100 |
| 179,686 | 10.001 s | 212.34 ms | 67,360 KiB | 100/100 |

RSS includes reference checks. Timings exclude browser rendering. Each run compares a deterministic sample with the existing camera lookup. Both paths use the same street source and distance function. Agreement checks the implementation only. Ground truth, physical accessibility, archive distribution, and Windows HDD throughput were not measured. Browser smoke tests in `web/tests/coverage_browser.py` exercise the additional filter and summary download when the offline pack is present.

### Stratified geographic sample plan

Measured on Linux (Python 3.12.16) without the regional OSM PBF/cell pack in Git, using `--synthetic-streets` (two temporary 20-scale cells containing synthetic single and parallel ways plus omitted neighbor cells to populate missing-map boundary rows) and `--sample 1000` with default seed `robotready-sample-v1`:

```sh
python scripts/benchmark_inventory.py --count 41527 --synthetic-streets --sample 1000
python scripts/benchmark_inventory.py --count 179686 --synthetic-streets --sample 1000
```

| Synthetic names | Build + audit + sample | Overview ms | Sample overview ms | Detail ms | Neighbor mean ms | Peak RSS KiB | Selected / cells | Reference checks |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 41,527 | 3.529 s | 69.27 | 34.57 | 0.50 | 0.202 | 48,320 | 1,000 / 6 of 6 | 100/100 |
| 179,686 | 15.065 s | 369.39 | 194.91 | 0.55 | 0.212 | 57,324 | 1,000 / 24 of 24 | 100/100 |

Both grids populated 7 of 8 strata (`inside:missing` empty):
- **41,527**: `inside:single` 2,619→143, `inside:multiple` 873→143, `inside:none` 9,474→143, `outside:single` 1,881→143, `outside:multiple` 627→142, `outside:none` 24,553→143, `outside:missing` 1,500→143.
- **179,686**: `inside:single` 2,619→143, `inside:multiple` 873→143, `inside:none` 115,039→143, `outside:single` 1,881→143, `outside:multiple` 627→142, `outside:none` 57,147→143, `outside:missing` 1,500→143.

These runs use synthetic filenames and synthetic street cells only; real regional OSM street distribution, directory traversal, Windows HDD latency, image decoding, browser rendering, and field accuracy were not measured.

### Sample subset audit (`sample-audit-v1`)

A synthetic Linux CLI smoke test of `python -m robotready.sample_audit --filename-order lat-lon --streets --streets-dir <synthetic> --budget 50 --exclude-control` over 120 generated filenames (18 cells of `0.01°`, 99 pilot-inside / 21 pilot-outside, 72 locations matching the read-only `panorama_trial.sample(root, 100)` control group) completed in `0.04 s` with zero image reads, held out all 72 control locations (`overlap_locations=0`, `overlap_files=0`), selected `48 / 48` eligible locations across `9 / 18` cells (`max_per_cell=10`, `median_per_cell=5.0`, `cell_evenness=0.9636`, `stratum_evenness=0.9887`). Unit tests in `backend/tests/test_sample_audit.py` separately verify duplicate file selection, representation/oversampling ratios, missing-`rights.json` / wrong-`source_root` rejection, header errors (`PanoramaShapeError`, `UnidentifiedImageError`, orientation flags, EXIF GPS conflicts, duplicate content hashes), private manifest path safety, and privacy allowlists. No real Windows archive was inspected.

### Durable worker resilience and relocation

`backend/tests/test_worker_resilience.py` (5 passed in 7.57 s on Linux with synthetic 2:1 panoramas and `mode="off"`, zero weights) exercises:

- Pause/resume via `home/PAUSE` without re-processing completed hashes (2 done, pause, 4 remaining processed once).
- Hard subprocess termination (`os._exit(42)`) while holding `writer.lock`, OS lock release, reset of 2 `running` rows to `pending` (`attempts=0`), and resumption with zero duplicate work on the 2 `done` rows.
- External disk move (`disk_a`/`meta_a` → `disk_b`/`meta_b`): rejection of mismatched `source_root`, escalated permissions (`inference=True`), missing files, and mutated SHA-256 digests without mutating SQLite config, followed by clean CLI `relocate` (no path leaks in stdout or `events.detail`) and resumed completion of remaining jobs.
- Model revision upgrade (`rev-v1` → `rev-v2`): different pipeline hash, rejection by `writer()` and `relocate()`, zero cross-revision reuse in `trial_cache.seed()`, and strict isolation of `street_notes` under the prior version key.
- Mid-run single corrupt file isolation (`state='failed'`, `error='ValueError'`) alongside healthy `done` rows and a verified SQLite `backup()` (`PRAGMA integrity_check == 'ok'`).

Windows drive-letter moves (`msvcrt.locking`) and power-loss HDD durability were not exercised on physical Windows hardware.

### Reference set schema and conservative association evaluation (`reference-eval-v1`)

`backend/tests/test_reference_set.py` (7 passed, zero warnings) verifies strict `reference-set-v1` validation, `human_verified` vs `synthetic_fixture` separation, abstention under `parallel_streets`, `intersection`, `opposite_sidewalk`, `panorama=True`, and `heading=None`, chronological-order / timestamp invariance (6 sequential poses spaced 10 m apart with `+03:00` timestamps produced identical reports across forward, reversed, shuffled, and timestamp-removed inputs; `heading_missing_auto_assigned=0`), wrong-segment and faulty-auto-assignment detection (`--fail-on-false-auto` exit code `2`), offline 25 m `street_context` tie handling, privacy allowlist canary checks, and offline `street-notes-v1.sqlite` draft export with `0o600` permissions and path guards.

An offline `synthetic_fixture` probe via `python -m robotready.reference_eval evaluate --region osm_city_eskisehir --fail-on-false-auto` using 6 poses derived purely from the committed Eskişehir pilot graph (`esk_parallel_01`, `esk_junction_01`, `esk_opposite_01`, `esk_single_01`, `esk_single_pano_01`, `esk_single_nohdg_01`) exited `0` with:

- `expected_abstain=5`, `correct_abstentions=5` (`100.0%`), `false_auto_assignments=0` (`0.0%`)
- `expected_match=1`, `correct_matches=1`, `wrong_segment_matches=0`, `missed_matches=0` (`match_precision=100.0%`)
- `heading_missing_cases=2` (`heading_missing_auto_assigned=0`), `panorama_cases=1` (`panorama_auto_assigned=0`)
- `flag_checks_passed=5/5`; reason histogram: `centerline=2`, `competing_edges=3`, `junction=1`, `missing_heading=2`, `panorama=1`, `side_conflict=1`

These metrics test software policy consistency on synthetic geometry probes only (`synthetic_only=true`, `ground_truth_for_city=false`, `routing_evidence=false`). Real human-verified Windows annotations, physical field survey labels, and regional OSM street cell packs remain unverified in this environment.

### Regional Eskişehir OSM topology and parallel-edge audit (`network-topology-v1`)

Measured offline on Linux using `python -m robotready.network_audit` with `--strict-integrity` (`narrow_robot_v1`, zero network access, zero display-line promotion) over the three committed ODbL-1.0 Eskişehir pilot extracts (Geofabrik `turkey-261216.osm.pbf`):

| Pack / Union | Nodes | Segments | Length (m) | Dedicated / Centerline | Components (max) | Exploratory SCC (max) | Junctions / Dead ends | Parallel footway pairs (`≤20 m, ≤25°`) | Centerline-near-footway | Blocked / Unknown / Compatible | Integrity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `osm_city_eskisehir` | 2,834 | 2,839 | 45,239.29 | 2,717 / 122 | 128 (311) | 188 (311) | 362 / 430 | 1,546 | 6 | 61 / 2,778 / 0 | PASS |
| `osm_city_eskisehir_kuzey` | 226 | 214 | 4,096.75 | 214 / 0 | 15 (93) | 19 (93) | 15 / 43 | 60 | 0 | 4 / 210 / 0 | PASS |
| `osm_city_eskisehir_sazova` | 1,445 | 1,494 | 15,451.65 | 1,472 / 22 | 22 (512) | 24 (512) | 151 / 71 | 892 | 0 | 2 / 1,492 / 0 | PASS |
| 3-pack union (`osm_city_eskisehir_regional`) | 4,366 | 4,413 | 63,613.46 | 4,269 / 144 | 157 (512) | 221 (512) | 517 / 522 | 2,443 | 6 | 65 / 4,348 / 0 | PASS |

The 3-pack merge deduplicated `140` shared raw OSM nodes (including boundary node `OSM_N_2228926200`, unused in Kuzey's clipped segment list), `668` unique ways (`7` cross-boundary ways stitched without renumbering), `0` invented bridges, and `0` topological multi-edge node pairs (`isolated_nodes=0`, `display_lines_promoted=0`). Sazova remained disconnected from Center/Kuzey. All `7` cross-boundary ways already had 100% of their nodes inside Center, and the sole topological component linking Center-exclusive (`17` nodes) to Kuzey-exclusive (`24` nodes) nodes crosses `blocked` segments (`steps` ways `435172642`/`435172644` and restricted `footway` `882554433`), so `strict` returns `no_path`, `exploration_unverified` returns `no_path`, and `gaps.diagnose()` returns `blocked`.

Offline synthetic tests in `backend/tests/test_regional_topology.py` additionally verify display-road filtering (`bare_vehicle_roads`, `sidewalk=separate`, `cycleway` without `foot`, `area=yes`), conflict rejection on mixed snapshots, missing-node non-bridging, and preservation of topological parallel edges across `plan_route()`, Pareto `find_alternative_routes()`, and `gaps.diagnose()`. Full-province regional PBF expansion requires an external OSM extract and optional `osmium`/`shapely` packages, which are absent from this VM; `routing_verified=false` remains true across all extracts.

### Multi-profile route comparison and uniform city verification (`route-compare-v1` / `city-verification-v1`)

Measured offline on Linux using `python -m robotready.city_verify --all-packs --strict` and `python -m robotready.city_verify --osm-file ../data/osm/sultanahmet_micro_osm.json --dataset-id osm_istanbul_sultanahmet_micro --strict` (`--wh-per-km 40.0`, default profiles `narrow_robot_v1` and `wider_robot_v1`, zero network access, zero display-road promotion):

| Dataset | Nodes | Segments | Parallel footway pairs | Display promoted | Synthetic abstention (false auto) | Strict found | Exploration top route (`narrow_robot_v1` / `wider_robot_v1`) | Verdict |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `osm_city_eskisehir` | 2,834 | 2,839 | 1,546 | 0 | 5/5 (0) | 0 | `343.5 m`, `53` unknown, `13.7396 Wh` (both) | PASS |
| `osm_city_eskisehir_kuzey` | 226 | 214 | 60 | 0 | 4/4 (0) | 0 | `272.0 m`, `34` unknown, `10.8816 Wh` (both) | PASS |
| `osm_city_eskisehir_sazova` | 1,445 | 1,494 | 892 | 0 | 4/4 (0) | 0 | `691.6 m`, `82` unknown, `27.6644 Wh` (both) | PASS |
| `osm_istanbul_sultanahmet_micro` (raw `sultanahmet_micro_osm.json`) | 97 | 101 | 167 | 0 | 4/4 (0) | 0 | `332.9 m`, `28` unknown, `13.3176 Wh` (both) | PASS |

The legacy pre-converted M2 fixture `data/osm/sultanahmet_pedestrian_dataset.json` predates `sidewalk=*`/pedestrian filtering and remains untouched. All four verified extracts yielded `strict_found_profiles=0`, identical exploratory corridors for both default profiles (because all non-blocked real OSM segments remain `unknown` without physical field measurements), `routing_verified=false`, and `ground_truth_for_city=false`.

`backend/tests/test_route_compare.py` (5 passed) additionally verifies divergent profile outcomes when replaying identical `Review` observations (`narrow_robot_v1` vs `wider_robot_v1` producing different statuses, lengths, unknown counts, bottlenecks, and estimated Wh), `diagnose(..., assessments=...)` reuse, strict validation rejections, and `POST /v1/routes/compare` under both local and `ROBOTREADY_PUBLIC_DEMO=1` modes (including the `max_candidates <= 5` demo cap).



# Local lake v1

Use a private, read-only source snapshot and a separate trusted local working directory outside version control and web roots. Keep external drives mounted at stable paths. Local disk with OS locking is required for SQLite WAL. Source and output may be on different drives. Do not use a mutable shared tree or links. Discovery from backend with the existing API dependencies installed:

    python -m robotready.lake discover --source "/path/to/source" --limit 100

Without a dataset-level rights.json in the source root only names/extensions and sizes are counted. The operator must have already verified and documented processing, privacy and derivative rights for every file. A declaration is not a licence verifier. Use a separate authorized snapshot if the original is immutable. Never include tokens. Example for generated fixtures only:

    {"source":"generated test cards","license":"owned","authorization":"created locally for testing","local_processing":true,"previews":true,"inference":false}

Supported optional sidecars in that same snapshot are coordinates.csv or coordinates.tsv (header), coordinates.json (array up to 4 MB) or coordinates.jsonl (one object per line up to 64 KiB). Use unique relative paths with forward slashes. The manifest is indexed on temporary disk, including when sampling images. Large manifests should be sliced before a pilot. Example:

    {"path":"day1/001.jpg","lon":30.52,"lat":39.77,"accuracy_m":7,"heading":90,"captured":"2025-01-30T12:00:00+03:00"}

Coordinates in the manifest replace the EXIF pose only after checking agreement. If the geodesic gap exceeds the greater of 10 m and the sum of known accuracy radii, both records stay in private metadata and the effective pose is empty. This is a review heuristic. Re-scan previous imports to apply it. A corrected manifest changes the pose, which clears the old match on scan. Manifests without a coordinate pair may supplement EXIF fields. Heading is true north clockwise in degrees. Optional pitch in degrees, left/right side relative to directed geometry. EXIF times without offset are retained as metadata only. No raw copies. Unsupported/corrupt inputs remain failed. The limit is a prefix of the directory traversal, not a representative sample. A full inventory streams paths and hashes, but does decode every authorized image within the limit to detect corruption.

## From sample to observations

From backend on any platform substitute absolute paths. On PowerShell set $env:ROBOTREADY_LAKE to the private output path or pass --home explicitly. Example below uses a POSIX shell.

    export ROBOTREADY_LAKE=/private/derived/sample-v1
    python -m robotready.lake scan --source /private/sample --limit 100
    python -m robotready.lake run --source /private/sample --limit 100 --workers 1 --batch 16
    python -m robotready.lake status --source /private/sample
    python -m robotready.lake candidates --source /private/sample --limit 10
    python -m robotready.lake review --source /private/sample --image 1 --segment OSM_W_28117036_0 --cue obstacle
    python -m robotready.lake backup --source /private/sample

Use an actual listed candidate for that image, or clear instead of a segment ID. A reviewer may mark obstacle or clear_view (visible scene only). No clearance assertion. Page candidates with --image as inclusive starting ID. A 20-record per-segment window flags opposing reviewer cues. Repeated SHA values count once in the window. Dates older than 365 days or in the future are flagged for review, missing dates stay unknown. Diagnostic thresholds are experimental, never probabilities.

Choose --region osm_city_eskisehir or another installed pack. --mode off (default) generates thumbnails when authorized, no neural inference. Use --mode apache for detector and relative depth or --mode research for all three including non-commercial SegFormer. Requires inference permission, installed weights and CPU runtime. Supply the same region, mode and source on every command. Pipeline version, weight fingerprints, revisions and regional file hash bind the output directory. Use a fresh directory on incompatible changes. Output is private, strip EXIF before previews, no face or plate blurring. Never redistribute without review.

Run limits count attempts including retries. Set --retries 0–5. Place an empty PAUSE file inside the lake to stop after a batch. Remove PAUSE and rerun run to resume. Interrupted running jobs return to pending under the next exclusive writer. Use retry for exhausted worker jobs after remediation. Rescan to detect repaired source files. Scan rehashes the selected prefix and retains absent records, so use a new lake for removals, permission changes or a different snapshot. Duplicates share model outputs but retain individual poses. Limit workers to available decode memory (up to 32 MP per input plus runtime), use small batches. A backup is an online validated database snapshot named backup.sqlite, never overwritten. For disaster recovery preserve the rights, source, optimized and thumbnail trees separately. With Studio and workers stopped restore backup.sqlite as index.sqlite in a fresh directory with matching derivatives, then run status and resume. Do not reuse old WAL files.

## Association

The existing OSM importer and AreaIndex build one bounded regional graph. A local tangent-plane projection refines WGS84 R-tree hits within 25–100 m. Up to ten nearest candidates are retained. Require known accuracy up to 10 m, distance within accuracy + 2 m, heading within 35° of the undirected edge, no competing line inside an additional 2× error + 1 m, no known side contradiction, steep pitch, junction endpoint or proxy centerline for an automatic candidate. Even that candidate is a camera association, never the object location. Manual review is independent of class scores and never modifies deterministic compatibility. Missing or outside locations remain unmatched. No calibrated match accuracy without ground truth.

## Reproducible gates

Run python scripts/benchmark_lake.py --count N from repo with the backend environment, each in a fresh process. Linux x86-64 Python 3.12.14, two workers, batch 32, local scratch. Measurements include scan, optimization, association and restart where applicable. RSS is process high-water mark (parent only), disk logical derived bytes after close, query mean over 100 warm segment summaries with artificial membership. Fixtures generated outside timing. Model timing includes provider-reported latency under concurrency.

|Sample|Scan + work s|Images/min|RSS MiB|Derived bytes|Mean SQL + summary ms|
|---|---:|---:|---:|---:|---:|
|100 synthetic|0.11 + 0.40|11687|67.3|350634|0.132|
|9 licensed Commons|0.20 + 18.09|29.5|1322.8|2418617|0.564|
|1000 synthetic|0.35 + 2.12|24300|68.6|2987244|0.109|
|10000 synthetic|4.22 + 15.97|29712|71.6|29671768|0.125|

Synthetic 80×60 PNG fixtures deliberately cluster near parallel paths, models off. Both larger runs forcibly terminated a child process during a claimed batch after 32 committed completions. Exactly N−32 jobs resumed. Real CPU research sample uses SHA-checked images with attribution in web/src/atlas/commons/CREDITS.md. Mean SegFormer 743 ms, YOLOS 969 ms, relative depth 1092 ms. Every sample association was ambiguous (zero unmatched, zero accepted). No labelled matching accuracy, no throughput extrapolation to real archives. Repeat with representative authorized geographic strata before scaling.

## Local Studio

After building web, set ROBOTREADY_LAKE and ROBOTREADY_LOCAL_PREVIEW=1 in the terminal that runs python -m robotready.local. On Windows use PowerShell $env:ROBOTREADY_LOCAL_PREVIEW="1". Do not expose this process via tunnels or proxies. Access controls are for a trusted single-user device, not authentication. The public demo never registers GET /v1/lake. Local requests require loopback client and Host plus X-RobotReady-Local: 1. Missing or changed permissions prevent reads. Region must match the pack fingerprint. Select the city and enable Yerel kamera noktaları. A viewport query returns at most 100 points. Zoom to narrow the selection. Click a marker or list item for one metadata-stripped preview if permitted, model cues and candidate segments. A segment shows its reviewed and tentative photo associations separately from compatibility. Unlocated files are available through the CLI. The source snapshot remains private. Never point web roots at the lake.

From repo root after building web, run python web/tests/lake_browser.py with Playwright installed. It creates ephemeral authorized inputs, runs the CLI and local server, and checks desktop and phone-width views. Set REAL_VISION=1 only for the nine-image noncommercial research run with weights present.

## Read-only drives and compute devices

For a drive that cannot be modified use --metadata pointing to a separate operator-controlled folder for rights.json and coordinate manifests. In this case rights.json must also contain source_root with the absolute path of the authorized image directory, e.g. "D:/RobotReady/photos". A declaration bound to a different path cannot authorize processing. Keep all three directories separate and pass the same --metadata each time. The operator is responsible for verifying rights before issuing a declaration. Point discovery at an isolated sample, never guess an archive root.

CPU is the default and the only device benchmarked here. For an independently configured ONNX Runtime environment exposing CUDAExecutionProvider, --device cuda requests a CUDA session per selected provider. It does not install drivers or GPU runtimes. Jobs remain queued if initialization fails. Individual nodes may still run on CPU. Do not interpret provider availability as measured GPU utilization. Use a distinct lake for each device and mode. There is no supported GPU deployment claim.

## Known boundaries

The pipeline v1 recognizes JPEG, PNG, WebP, single-frame TIFF and AVIF when supported by Pillow. HEIC is inventoried as an unsupported input. Coordinate files have an explicit schema, no guessing of source CRS or column mapping. A full archive scan is an explicit operation and reads file contents to verify integrity. The processing queue avoids repeating successful inference. Every source path in a snapshot has an independent job, while identical bytes share a result. A crash can repeat an uncommitted batch. The storage layout is disposable derivatives plus a versioned SQLite index, not a distributed service. The measurements above cover Linux. Windows/macOS, disconnected storage and real multi-terabyte archives need separate validation.

Final Chromium smoke timings for clicking Eskişehir and waiting for its 2839-edge count with a locally configured archive (one cold desktop and one warm mobile-width load, shared cloud CPU under concurrent test load): 100 synthetic 1.72 s / 1.56 s, nine research photos 2.51 s / 1.60 s. Camera markers and previews are separately requested after the initial map. These are smoke observations, not a latency SLA.


## Sample preflight

Run python -m robotready.lake preflight --source /private/sample --metadata /private/sidecars --limit 10 before scan. It uses a temporary disk index without a persistent lake, model sessions or network access. Exit 0 means sample_ready, 1 means review and 2 means blocked. Only aggregate diagnostics and fixed error identifiers are returned. Geographic counts refer to the selected pack envelope. A candidate is a tentative association only. The CLI does not enforce preflight for subsequent independent scans. Permissions are always checked. Standard discover and scan reports remain private.

Manifest records are exact relative paths, case sensitive, with Windows separators normalized. UTF-8 BOM, comma, tab or semicolon delimiters, decimal commas, Turkish and English column aliases are accepted. Each text record occupies one line of at most 65536 characters. Reject unknown or duplicate columns and paths, unsafe paths, invalid CRS, ranges or datetimes. Diagnostics use a one-based record number, with zero for file-level errors. An invalid JSON array may report the first record because the array is parsed as a unit. The preflight cap is 100 images, 10000 total sidecar records and 8 MB per file (4 MB JSON). Production scan uses streaming text and disk indexing without the sample record cap.

Validation on the nine Commons thumbnails used a detached UTF-8 BOM semicolon CSV with Turkish headers and coordinates from data/manifests/eskisehir_photos.json. All nine paths resolved and all nine positions fell in the central pilot. Heading and positional accuracy were absent so all nine associations required review. All original SHA-256 digests were unchanged. This is an intake check, not a labelled geolocation accuracy experiment.

A metadata-only update that leaves image content and effective pose unchanged preserves completed jobs and manual associations. If the pose changes, the old association is removed and a new match must be evaluated. A repeated image hash can still reuse the stored visual result.

## Association review and boundary checks

The same reason codes drive automatic decisions, the preflight review_reasons histogram and GET /v1/lake image detail. Counts overlap and describe the nearest edge, independently of any manual selection. In-pack positions only. The candidate search radius is clamped to 25–100 m and uses 3 × reported error + 3.1 m. The competition threshold is nearest distance + 2 × error + 1 m. The largest acceptable nearest distance is error + 2 m. A further 0.1 m covers displayed distance rounding. If the competition circle reaches a pack edge, the decision remains ambiguous. Example: for a 10 m error, lines at 11 and 29 m should both be considered. A fixed 25 m query could previously miss the second one.

Use python -m robotready.lake rematch with the original lake options to refresh old candidate and ambiguous rows from stored poses. It skips manual and unmatched rows including deliberately cleared matches. Each batch commits, PAUSE stops before the next batch, --image starts at an inclusive ID and next_image is the continuation cursor (null when exhausted). Repeated pages are idempotent. It does not update changed input metadata, re-run inference, or rewrite the source. Inspected historical associations retain their stored status until refreshed.

The 11 generated geometry tests in backend/tests/test_association.py cover parallel alternatives, headings, missing pose fields, a T intersection, a vehicle proxy and clipped boundaries. They test policy behavior only. No field accuracy or physical compatibility follows from these tests.

## Synthetic scale checks on Linux tmpfs

- The existing 100,000-image queue benchmark was started on baseline f1894de before the association refactor. Reproduction on a machine with sufficient RAM-backed space uses `TMPDIR=/dev/shm python scripts/benchmark_lake.py --count 100000`. No personal data. 80×60 generated PNGs, two workers, batch 32, inference disabled. Scan took 32.68 s and work including process recovery took 125.00 s. 32 committed jobs survived a deliberately terminated child and 99,968 remaining jobs finished. All 100,000 clustered poses were ambiguous. Parent peak RSS was 74.96 MiB, excluding the memory backing the filesystem and child process. Derived logical file sizes totalled 309,004,531 bytes. This tests process restart, not power-loss durability, disk throughput or model inference.
- A first ad hoc viewport probe overlapped temporary fixture cleanup. Discarded that probe and isolated the viewport suite in its own temporary directory. Run `TMPDIR=/dev/shm python scripts/benchmark_viewport.py --count 1000000` or substitute the smaller sizes below. Synthetic grid rows only, no image generation or inference. Each cell is median / nearest-rank p95 in ms from 50 FastAPI TestClient requests including JSON decoding. Queries asserted returned coordinates, counts and truncation for each request. No browser, network or cold disk timing. Shared-host contention varies between runs.

|Indexed positions|Dense, capped at 100|Sparse, 24|Empty|
|---:|---:|---:|---:|
|10,000|5.325 / 12.625|3.732 / 14.047|2.487 / 5.760|
|100,000|4.262 / 9.146|3.091 / 4.387|2.795 / 6.358|
|1,000,000|3.429 / 12.865|2.561 / 3.329|2.491 / 6.720|

These results do not establish throughput for a million photos. Repeat on actual storage with representative sizes after rights and sample review.

## Full 360° images

For a homogeneous sample of verified full-sphere 2:1 equirectangular images add --panorama to preflight, scan, run and all subsequent CLI operations on a fresh lake. The aspect ratio alone triggers a preflight hint, never an automatic projection choice. Preflight blocks non-2:1 images in this mode. The existing single-frame 32 MP decode cap applies. Ordinary photos keep the original configuration hash.

The worker uses six overlapping 448×448 level perspective views with 80° fields of view and relative yaw 0, 60, 120, 180, 240 and 300 degrees clockwise from the image centre. It wraps across the horizontal seam and samples bilinearly. The input is resized to fit 1600 pixels before projection. This is a horizon band. Nadir and zenith are excluded. Obscured ground remains unknown. No world orientation, metric scale, curb clearance or robot access is inferred. A panoramic pose always abstains from automatic edge assignment. Manual links are camera context only. A single heading does not orient all six views.

Per-view results stay separate to avoid summing duplicate detections or attributing opposing sidewalks to a single segment. Expect six provider calls per model per new image. Only save thumbnails when previews are authorized. GET /v1/lake with image returns relative angles and the overview. Passing yaw selects one view. Automatic observations cannot change scoring. Test geometry with pytest tests/test_panorama.py from backend and inspect the synthetic panorama with TEST_PANORAMA=1 python web/tests/lake_browser.py after a web build. REAL_VISION=1 exercises the three providers on a generated colour chart, not a labelled street benchmark.

### Filename-only intake

From backend run `python -m robotready.lake names --source "/private/archive" --limit 100`. This walks directory entries without opening images or writing a catalog. Counts include candidate axis order and pack bounding boxes, which can overlap. The parser accepts exactly two positive two-digit decimal degrees with 4–15 fractional digits each, decimal dots or commas and separators such as spaces, underscores, commas or semicolons. A coarse envelope (35–43 N and 25–46 E) checks plausibility only. No border or GPS validation is implied.

Confirm the format independently. Supply `--filename-order lat-lon` or `--filename-order lon-lat` consistently for authorized preflight, scan, run and subsequent operations in a fresh lake. Omit the option to keep existing manifest and EXIF behavior. See DATA_CONTRACT.md for conflict handling. Filename-only checks do not replace integrity checks on a completed download.

### Crash recovery and moved external disks

`store.lock(home)` relies on the OS to release `writer.lock` after a hard process exit; the next `writer()` call resets leftover `state='running'` rows back to `pending` (`attempts=max(0, attempts-1)`) while keeping `done` rows and results intact. When an external source or metadata folder moves to a new path or drive letter, update only `source_root` in `rights.json` and run from `backend`:

```sh
python -m robotready.lake relocate --source "/new/path/to/archive" --home "/path/to/lake" --metadata "/new/path/to/meta"
```

The command verifies identical permissions, unchanged pipeline/model/network hashes, and SHA-256 digests of every indexed file before updating `config.document`. If the model revision changed, create a new lake rather than relocating; prior `results` and `street-notes-v1.sqlite` entries remain isolated under the previous hash.


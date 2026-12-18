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

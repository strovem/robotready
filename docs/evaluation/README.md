# RobotReady Evaluation Boundaries (M0–M5)

- **Software Correctness vs. Empirical Validation:**
  - Backend (`pytest -v`: 49 tests) and frontend (`npm test`: 3 tests) verify schema integrity, `unknown=null` preservation, monotonic scoring boundaries, uncertainty-interval blocking, strict routing exclusions, GeoJSON/OSM CRS/topology checks, and HTTP API/dashboard contracts.
  - These tests do **not** validate real-world urban sidewalk passability, physical robot safety, or legal right-of-way.
- **Vision Qualitative Smoke Log (`m3_vision_evaluation.json`):**
  - `Xenova/segformer-b0-finetuned-ade-512-512` (CPU ONNX, rev `d3e5499fa8701ff0453ca940a8dfeae39b2f1504`) executed real inference on 5 authorized images (`data/manifests/vision_manifest.json`) in `211–748 ms/image`.
  - No pixel-level ground-truth mIoU, precision, or recall claims are made.
  - Metric outputs (`width_m`, `slope_pct`, `step_m`) are strictly `null` for all monocular image analyses.
- **OSM Micro-Import (`osm_sultanahmet_pedestrian_v1`):**
  - 28 nodes and 22 ways imported from OpenStreetMap API v0.6 under `ODbL-1.0`.
  - Missing physical dimensions and unmapped road-centreline sidewalks remain `null`, resulting honestly in `unknown` / `no_path` under strict routing.

## ADE20K validation subset, 10 images

[Measured results](ade10.json) from the quantized SegFormer CPU adapter. This noncommercial research sample contains indoor scenes and includes both original fixtures byte-for-byte. Never pool the two reports or compare them as model improvements. Only one frame has sidewalk labels. Stairs have no reference support. This cannot estimate city-level reliability, detector precision or depth quality.

| Class | Images with label | Reference pixels | IoU | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Sidewalk | 1 | 22518 | 18.25% | 80.54% | 19.09% |
| Road | 2 | 31838 | 49.96% | 52.38% | 91.53% |
| Person | 5 | 10586 | 26.11% | 73.05% | 28.89% |
| Car | 2 | 16709 | 73.09% | 85.76% | 83.19% |

Pool confusion counts across all ten frames including false positives in negative images. Ignore void 0, subtract 1 from raw IDs, nearest-neighbor resize of 128×128 argmax. Each macro average excludes its own undefined denominators, shown as null per class. Median predict time was 359.1 ms in one Linux CPU run, excluding model loading and output rendering. Peak process RSS includes PyArrow and the interpreter.

Use only authorized data for noncommercial research. See [MIT terms](https://ade20k.csail.mit.edu/terms/) and [Zhou et al., ADE20K](https://ade20k.csail.mit.edu/). The [mirror](https://huggingface.co/datasets/nielsr/ade20k-demo) supplies no independent license grant. No images or masks are redistributed here. Acquire the validation parquet at the exact source in ade10.json if authorized. The evaluator checks SHA-256 before parsing. From backend after the regular Python setup:

```bash
python -m pip install pyarrow==20.0.0
python -m robotready.providers.vision.setup_model --weights-only
python -m robotready.providers.vision.evaluate_ade /path/to/validation-00000-of-00001.parquet
```

## Local SQLite catalog performance

Monaco sample, 8,106 nodes, 8,500 segments, source and attribution in [monaco.json](monaco.json). Measured sequential FastAPI TestClient calls on a shared Linux CPU with no model weights available. Two separate copies of the same pre-catalog database, one warmup request per endpoint followed by ten measured requests. The first catalog call includes one-time migration. Health follows the catalog requests. No network, route search or browser timing is included.

| Endpoint | Before first (ms) | After first (ms) | Before warm median (ms) | After warm median (ms) |
|---|---:|---:|---:|---:|
| /v1/datasets | 508.43 | 692.27 | 275.30 | 4.02 |
| /health | 284.99 | 4.19 | 257.84 | 3.65 |

The old implementation decoded all stored networks on every list or health request. The new catalog pays a one-time indexing cost for old rows and stores summaries transactionally on new writes. Run `python benchmark_catalog.py /path/to/city.sqlite` from backend to repeat on a temporary SQLite snapshot. For a before comparison run the script with the backend from f602516. These measurements do not establish city routing or production throughput.

## Monaco evidence gap smoke test

For the same OSM snapshot, with narrow_robot_v1, start at the lexicographically smallest node in the largest strongly connected component. Select the farthest reachable node by directed unweighted hop count, breaking ties by lexicographically largest ID. Run this procedure on topology and then on the graph without known blocked links. Both strict route queries returned no path.

* OSM_N_10025656374 → OSM_N_1696714052, 243 topology hops, diagnosed blocked.
* OSM_N_10025656374 → OSM_N_12642567685, 205 hops after exclusions, diagnosed missing_evidence. All 205 identified segments lacked sufficient width, obstruction, slope, step and soft coverage evidence. 133 also required surface compatibility review.

This is a deterministic graph check, not an assertion about current physical infrastructure. © OpenStreetMap contributors, ODbL-1.0.

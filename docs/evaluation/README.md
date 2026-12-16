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

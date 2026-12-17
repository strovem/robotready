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

# Third-party register for the intelligence extension

No third-party source or weights from the [research matrix](docs/RESEARCH.md) were vendored. It records upstream licenses, versions, links and deferred artifacts. Existing Python dependencies and extras are declared in backend/pyproject.toml. This extension uses existing NumPy (BSD-3-Clause), Pillow (HPND), Pydantic (MIT), httpx (BSD-3-Clause) and Python SQLite bindings (SQLite public domain). Web packages remain in web/package-lock.json.

- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0. Extract sources and rebuild steps in MAP_FIRST.md.
- Benchmark photos only under their individual credits in [Commons inventory](web/src/atlas/commons/CREDITS.md). No rights to private images follow from this.
- Existing YOLOS Tiny and Depth Anything V2 Small ONNX providers declare Apache-2.0. NVIDIA SegFormer ADE20K is restricted to non-commercial research. See README and provider manifests for revisions. Operators must check separate local VLM licenses before use.

# RobotReady — Master Plan v0.1
**Product definition:** decision-support software for assessing urban pedestrian segments against the capabilities of different hypothetical wheeled service/delivery robots. The initial goal is a demonstrable technical prototype, not public robot operation.

## Problem and product
Manufacturers, logistics operators and urban planners may need to understand whether routes are physically compatible, which gaps must be inspected, and what infrastructure changes could improve access. RobotReady ingests independently licensed geospatial data and permitted images, records evidence, applies explicit robot-specific constraints, and plans modelled routes. Existing international sidewalk robotability work means global novelty is not established; differentiate through robot-specific constraints, explainability, evidence provenance/uncertainty, obstacle-aware routing and optional connectivity. Turkish commercial market gap is a hypothesis, not a verified first-in-country claim.

## Scope and definition of done
MVP runs locally with a reproducible offline demo:
- A small explicitly synthetic pedestrian graph (minimum 8 segments, alternative route, disconnected/blocked/unknown examples) and at least two hypothetical robot profiles.
- Independent public-data importer for a small permitted OSM area; retain attribution and missing attributes; do not fabricate pedestrian links. Optional if network is unavailable, not silently replaced with real-looking fixtures.
- Evidence schema with provenance, time, method, units and uncertainty.
- Explainable hard constraint and weighted suitability evaluator; handle unknown separately.
- Route graph solver that excludes blocked/unknown edges by default, returns failure if disconnected, and explains chosen route.
- A real image-inference adapter using one appropriately licensed pretrained model, if local constraints allow. Optional model setup is isolated; actual model smoke test is required before claiming real vision functionality. It detects relevant supported classes, not exact dimensions.
- Minimal FastAPI API, documented schemas and repeatable automated tests.
- TypeScript + MapLibre map dashboard with fixture/import distinction, robot profile comparison, evidence details and route interactions. UI follows actual API behavior, not decorative controls.
- README: setup, demo, tests, limitations and data/model licenses. No claims of field validation.

## Architecture (one backend, modular packages)
    robotready/
      AGENTS.md
      MASTER_PLAN.md
      DATA_CONTRACT.md
      TASKS.md
      PROJECT_STATE.md
      PROMPTS.md
      README.md
      backend/
        pyproject.toml
        robotready/
          models.py
          core/score.py
          core/profiles.py
          core/route.py
          providers/geo/
          providers/vision/
          api/
        tests/
      data/
        synthetic/
        manifests/
      web/                 # later milestone
      docs/
        decisions/
        evaluation/
      .gitignore
      .env.example

Python package name: robotready. Start with pure Python/Pydantic + networkx + pytest; FastAPI app follows after deterministic core. Local GeoJSON and files first; only adopt SQLite/PostGIS when needed for persistence and spatial queries. Do not require a cloud DB, Docker, API key or GPU for core. When spatial imports are added, consider OSMnx or direct Overpass data with policy-compliant small requests and offline sample fallback. For geo measurements use suitable projection/metres, not degree arithmetic; ISO timestamps and WGS84 GeoJSON longitude, latitude order.

## Modules
1. **Geo provider**: load a small permitted dataset; map explicit pedestrian segments, retain source attributes, identify topology and unknowns. No assumption that a road centreline equals a sidewalk. No inference of width without evidence. If fetching a region, follow source usage limits and provenance.
2. **Vision provider**: interchangeable interface; start with one actual pretrained semantic/object model after verifying local compatibility and permissive weight license. Candidate families: SegFormer, YOLO variants, other compatible models. Model output: classes, masks/boxes, model version, confidence where provided, uncertainty note; no guaranteed curb/sidewalk classification without supported classes. Do not use exact metric geometry from monocular depth. Model licenses differ by implementation/checkpoint; make commercial-use review explicit. Avoid huge automatic downloads; run CPU-compatible first. Retain mock provider only for deterministic tests.
3. **Terrain/network adapters**: interfaces only initially. Add optional elevation or connectivity observations after reliable permitted source is available. No fake cellular measurements, and regional raster elevation cannot establish curb height or short-segment slopes.
4. **Core**: evaluate model-specific constraints; transparent configurable weights; report score, coverage, status, reasons and evidence. No LLM dependency in final decision logic. Version rules and profiles.
5. **Routing**: node/edge graph with positive costs, explicit directedness and model-specific constraints, default strict unknown policy, route explanations.
6. **API**: input validation, errors, endpoints; local-only by default. File upload optional after model integration. No unnecessary persistence, public auth or cloud deployment yet.
7. **UI**: map and panel, profile switcher, inspect segment, show coverage, unknown vs blocked, path selection, optional image analysis. Separate imported data from synthetic fixture. If tiles unavailable, draw graph using local geometry instead of faking a map. Attribution required. No reliance on Google Maps.

## Phases
M0 bootstrap; M1 deterministic vertical slice; M2 API and independent data importer; M3 actual vision adapter and evaluation; M4 map/dashboard; M5 integration and QA. See TASKS.md for concrete gates. Aim for a demonstrable slice early, before spending time on complex AI models. If time is limited, prioritize a tested core + API + at least one real vision smoke test + functioning map of clearly identified data.

## Later, not now
Field study (with permission), measured ground truth for width/slope/barriers, pilot meetings, privacy/operational/legal review, human accessibility validation, reliable cellular measurement, opt-in mobile scanning, persistent PostGIS, multi-user cloud API, digital twin. Validate customer demand before commercialization. No "Turkey's first" without deeper IP/company due diligence. No robot operation or safety claim until appropriate testing and authorization.

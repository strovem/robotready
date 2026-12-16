# RobotReady — Coding Agent Instructions

## Mission
Build a research-grade, manufacturer-independent urban robot readiness decision-support prototype. Do not build or control a physical robot. Optimize for a reproducible engineering core, explainable decisions and honest evidence, not a visually impressive mockup.

## Read before changing code
1. MASTER_PLAN.md — product and technical architecture
2. DATA_CONTRACT.md — canonical schemas, scoring and routing behavior
3. TASKS.md — sequential milestones and acceptance gates
4. PROJECT_STATE.md — current state, last tests, next ticket
5. PROMPTS.md — how to start or hand off work

In the initial package there is no application code. Inspect the repository first; if a project already exists, adapt rather than replacing existing work. Only implement the earliest unfinished milestone unless the user explicitly changes scope. Keep changes small and reversible.

## Engineering rules
- Use a small Python monolith with clear modules first, not premature microservices. Python 3.11+, FastAPI/Pydantic, pytest, networkx, GeoJSON; TypeScript UI later. Choose compatible versions after checking actual local environment and package docs; pin resolved dependency versions. No mandatory paid keys or GPU to run the core.
- Pure deterministic decision functions must not depend on AI or internet access. Use typed interfaces and provider adapters for optional models, data sources and storage.
- Treat AI inference, deterministic scoring, and routing as different layers. Do not call every algorithm an AI. Do not train from scratch in MVP. A stub is not a model; explicitly mark it simulated. Use an optional actual pre-trained model only with documented model/weights/data licenses. If no model can run locally, keep the adapter and reproducible setup, label vision stage incomplete.
- All inputs carry provenance, timestamp if available, measurement method, source type and uncertainty. Unknown is null, never invented. Synthetic/test and real data must be visibly distinguishable and never silently combined into verified evidence.
- Robot limits are hypothetical profiles unless vendor specifications are actually verified. Never present a computed route as deployment-ready, a legal approval, or a safety guarantee. Human pedestrian access takes priority. Keep hazards and unverified segments out of default routing.
- Do not scrape Google Maps, Street View or Earth imagery, or build derived datasets from them without suitable explicit rights. Use licensed OSM imports, user-owned images or properly documented licensed data. Mapillary is optional after checking API, coverage, attribution, and applicable terms. Follow ODbL for OSM data and map tile provider policy; no bulk public tile downloads. Keep source and license records in data manifest; no copyrighted images in fixtures without permission.
- Do not invent validation results, confidence scores, network measurements, or claimed competitors. An actual offline fixture test is not field validation. Do not estimate physical dimensions as exact from one image or assume an OSM road has a mapped sidewalk.
- No credentials in source. Use .env.example, .gitignore and safe default settings. Restrict uploads by size/type, don't persist raw images by default, avoid recording personal data; do not send images to external AI without explicit consent and verified terms.
- Do not deploy, enable billing, install huge model weights or require paid third-party APIs without user approval. For dependency installation and network calls follow the host's permission rules. If blocked, document exact limitation and continue with offline tests where possible.
- Prefer a single clean local run command per service. Use automated tests. Do not assert that tests passed unless executed. Add reproducibility notes and honest limitations in README.

## Each milestone
1. Inspect state and list intended changes.
2. Implement only selected ticket; use actual repository files, not just a plan.
3. Run the acceptance tests; record commands, outcomes, and blockers.
4. Update PROJECT_STATE.md, TASKS.md and README as appropriate.
5. Show concise diff/summary, how to run, known limitations, and one next milestone. Stop before starting another milestone.
6. If Git exists, avoid touching unrelated changes; do not push, publish or commit unless requested.

## Output language
User-facing summaries and UI in Turkish initially. Code identifiers, schemas, tests, conventional commit descriptions and technical docs can be English. Explain tradeoffs plainly.

## Non-goals
Field campaign, campus pilot, mobile app, robot actuation, full-country coverage, real-time navigation, commercial launch, and pitch deck are deferred. Keep interfaces extensible without building these now.

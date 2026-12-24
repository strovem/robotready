# Data and decision contract v0.1

## Required domain objects
Implement these as typed models with validation. Names may be adapted, but semantics must stay consistent. Document migrations if changed.
- Evidence: id, source_type (synthetic | osm | licensed_imagery | user_image | manual | other), source_reference, license_id, observed_at (nullable), ingested_at, method, quality/confidence (nullable with basis), status (observed | estimated | unknown), notes. Synthetic remains synthetic even with a numeric value. Unknown is null, not zero.
- Measurement: value (nullable), unit, evidence_ids, uncertainty_interval (nullable pair), method/status. Distinguish qualitative classification from calibrated metric measurement.
- Segment: id, from_node, to_node, GeoJSON LineString, length_m > 0, directed flag, pedestrian_allowed (true/false/null), width_m (clear width), slope_pct (absolute maximum along segment), step_m (maximum step), surface_rating_0_100, obstacle_rating_0_100, crossing_rating_0_100, network_rating_0_100, evidence_refs; each measurement nullable. obstacle_rating = 100 if *known* unobstructed by relevant obstacles, 0 if poor. If an observed obstruction prevents passage, use a separate hard-block flag. Preserve direction if data supports it; otherwise note uncertainty.
- RobotProfile: id, name, width_m > 0, clearance_margin_m >= 0 per side, max_abs_slope_pct >= 0, max_step_m >= 0, require_network bool, minimum_network_rating (nullable), applicable surface rules, source_type (hypothetical or documented), provenance. Two example hypothetical profiles: narrow robot (0.55 m width, 0.10 m margin per side, 8% slope, 0.03 m step); wider robot (0.80 m, 0.15 m margin, 5%, 0.02 m). All are demo parameters only, not real operational limits.
- ScoreResult: segment_id, profile_id, status (compatible | blocked | unknown), issues list of criterion/status/reason/evidence, score_0_100 (nullable), coverage_0_1, hard_checks_complete bool, rule_version, source_type set, evaluated_at.
- RouteResult: start/end nodes, profile, mode, status (found | no_path | invalid_input), segment ids, length_m, cost, warnings, blocked/unknown exclusion summary, rule_version. Route scope is modelled planning only.

## Decision logic (proposed experimental v0.1)
1. Evaluate hard conditions: explicit pedestrian access prohibition/obstruction, clear width >= robot width + 2*clearance, abs(slope) <= max_abs_slope, max step <= robot limit, any documented incompatible surface, required network if configured. A known hard failure => blocked. Otherwise missing or insufficient hard evidence => unknown. If relevant margin falls inside measurement uncertainty interval, mark check unknown (do not pass). Preserve issues even if another check fails. If no hard-check issue and all required evidence is available => compatible (modelled only, not safe/legal).
2. Soft score: width suitability, surface quality, slope suitability, obstacle rating, network rating, crossing rating. Proposed weights 25, 15, 15, 20, 15, 10 (sum 100). Choose and document explicit bounded monotonic mappings for width/slope relative to robot limits. No claim weights are empirically valid. Keep hard constraint separate regardless of score.
3. Score only over known criteria, normalized by known weights; coverage = known weight / total applicable weight. Nonapplicable criteria are excluded with reason; unknown remains missing. If coverage < 0.60, return null score. Mark partial scores clearly and never compare without coverage. Preserve exact criterion values and explanations. No soft score can override blocked/unknown. Expose uncertainty in result.
4. Routing: strict by default, use compatible edges only; disallow edges with null score for the cost model unless explicitly implement documented fallback. Example cost = length_m * (1 + 2*(100-score)/100), always positive. Do not return a path if no eligible connected route exists. Optional exploration mode can show unknown segments only after explicit user selection, prominently flagged as unverified; not necessary for MVP. Do not represent computed route as robot control.
5. Validate ranges and units; reject duplicate segment IDs or inconsistent node references. Output real vs synthetic explicitly. Ensure scores do not increase incorrectly when a relevant dimension worsens (test edge cases).

## API target (M2)
- GET /health — readiness status
- GET /v1/profiles
- GET /v1/segments
- GET /v1/segments/{id}/assessment?profile_id=...
- POST /v1/routes — {start_node, end_node, profile_id}; validation and no-path result
- GET /v1/dataset — manifest, attribution, mode synthetic/imported/mixed with per-record provenance
- Later POST /v1/vision/analyze — validated image, provider availability and evidence; if unavailable, return explicit error, not a fabricated output.

## Evaluation
Offline deterministic synthetic tests demonstrate software correctness, not empirical accuracy. Separate actual vision smoke test from mock tests. For open licensed images maintain manifest with source URL, license/attribution, model revision and expected qualitative classes; record results honestly. Never claim a route is physically safe, validated, or ready for public deployment.

## Studio extension

POST /v1/routes/review accepts the normal route request plus reviews keyed by segment ID. Each value is the same Review object accepted by POST /v1/segments/{segment_id}/review. Scores and the request policy apply to reviewed segments only. Other segments retain the deterministic baseline. Results contain per-segment evidence, decisions, a temporary route and attribution. They never write route audits or mutate the dataset.

The vision list holds user-associated model ID, revision, derived estimated image evidence, obstacle_cues and surface_cues. The API cannot authenticate the image location or a submitted model claim. Simulated evidence cannot be linked to imports. Possible obstacles or steps veto a positive strict decision pending inspection. A visual cue can never clear a block or supply metric geometry. Relative depth is contextual only. This deliberately conservative rule can flag off-path objects. Absence of a cue does not prove absence of hazards.

Agreement preserves the full envelope of reported intervals. Missing intervals are treated as point reports solely for conflict detection. No interval denotes unknown precision. Contradictory observations cannot clear an existing block. reported_calibrated describes a dated observation declared calibrated by its source. It is not independent verification.

## Stored urban evaluation

GET `/v1/vision/evaluation` returns the pinned offline experiment summary in `data/manifests/urban_eval.json` or 404 when absent. It is independent of inference availability and public-demo restrictions. Precision, recall and IoU are pixel fractions in [0, 1] or null when undefined. Differences and their paired bootstrap percentiles use fractional units. The interface multiplies differences by 100 for percentage points. `negative_images_with_any_prediction` counts frames without reference pixels of the requested class containing at least one non-void pixel predicted as that class. The report describes a dataset sample. It must not supply per-image confidence or relax route checks.

## Surface rating gate, rule 0.2.0-exp

RobotProfile.require_surface_rating defaults to false for backward compatibility. When true, apply the existing inclusive lower-bound check to surface_rating_0_100 against minimum_surface_rating. Missing or threshold-straddling evidence yields unknown. An upper bound below the threshold blocks. Surface material exclusions remain independent. Weighting and soft-score coverage stay unchanged. Hypothetical repairs can improve a known failing rating. Missing ratings require measurements and remain unknown. A user-defined rating is a policy input, not a sensor observation.

## Alternative route energy scenarios

POST `/v1/routes/alternatives` retains optional `wh_per_km` and candidate `estimated_wh`. Optional `energy_scenario` requires a positive nominal rate, `start_pct` and `reserve_pct` with 0 ≤ reserve ≤ start ≤ 100. Optional `high_wh_per_km` must be at least nominal. Usable energy in Wh equals profile capacity times the difference of start and reserve percentages divided by 100. One-way route demand equals candidate distance in km times the supplied rate. Margins subtract demand from usable energy. Positive margins exclude the reserve.

Without a rate the energy object is null. Without capacity or an explicit scenario the budget is unknown. The five status values are unknown, exceeds (nominal demand above budget), nominal_only (fits, high rate absent), sensitive (nominal fits but high exceeds), and within_range (both fit). Compare before rounding the displayed energy. Conditioning on a fixed rate makes energy proportional to distance. This scenario does not re-rank alternatives, modify strict compatibility or certify return range. No battery derating, grade, temperature, payload, idle or charging model is assumed.

## Local profile portability

The JSON transfer format is a single RobotProfile, up to 64 KiB when serialized. POST accepts hypothetical profiles with a unique ID of 1–128 word characters, dots or hyphens, excluding reserved JavaScript prototype names. IDs are append-only to preserve historical references. GET /v1/profiles and /health expose profile_storage as session, sqlite or read_only. Only one server process per local store is supported. At startup, validated local profiles load after built-ins. Public demo mode excludes stored profiles. A profile download contains no route or image data.

## Stored network visibility

Local SQLite dataset summaries are written in the same transaction as the network. Legacy rows are indexed on first catalog access. The API still uses the validated original payload for graph operations. Public-demo endpoints resolve only built-in examples and exact additional IDs listed in ROBOTREADY_PUBLIC_DATASETS. Unlisted networks return 404 even on direct access.

## Alternative route exposure

`ranking` is balanced (default) or distance. `uncertainty_penalty` is a nonnegative scenario parameter up to 100, default 0. For each eligible segment search_cost adds the chosen base (original modelled cost or length in metres) and penalty × uncertain metres. This affects path generation before the candidate limit. The original `cost` remains available. Distance ranking in exploration can prefer an unknown shortcut. Neither setting admits blocked segments or enables exploration implicitly.

`uncertain_m` sums each traversed segment length once if an assessment flags uncertainty, partial coverage, incomplete hard checks, unverified status or uncertain direction. `unverified_m` is the subset admitted only by exploration. These are lengths of affected segments, not a probability or surveyed hazard extent. `detour_m` compares against the shortest path in the same eligible graph, even when it is outside the returned candidates. Positive penalties add minimization of uncertain length to the original Pareto objectives. The Pareto set remains limited to returned candidates.

## Evidence-gap diagnostics

GET /v1/routes/evidence-gaps requires dataset_id, profile_id, start_node and end_node. The response is a planning checklist, never a route. A directed topology search including all links distinguishes disconnected endpoints. Excluding blocked segments then yields blocked if all directed paths are interrupted. Otherwise a deterministic lexicographic shortest-path search minimizes the number of unresolved segments, then unresolved hard criteria plus one gate per insufficient score, then length. Zero unresolved segments means strict_connected. Otherwise missing_evidence returns the unresolved subset of one minimum-gap corridor in traversal order. Missing soft inputs are listed for context and are not all individually mandatory.

### Map photo context

GET /v1/map/photo-archive?dataset_id=osm_city_eskisehir returns attributed historical records with camera lat/lon, acquisition date, source digest, model revision and inference timestamp. The photo layer does not modify the canonical segment or its measurements. Each nearby result contains a count, at most ten segment IDs sorted by projected point-to-line distance and assigned=false. The 25 m radius is a search window only. Recompute after any network change.

POST /v1/map/photo-nearby accepts a local multipart file and packaged dataset_id query parameter. A valid photo with no GPS returns location_available=false. With valid in-region GPS, an empty list can mean no mapped edges near the camera. No precise camera coordinates or EXIF fields are returned for uploads. Demo writes remain disabled. User-confirmed associations exist only as non-metric model summaries in tab memory. They have no effect on route eligibility.

### Offline lake v1 (separate SQLite user_version 1)
Source snapshot plus relative path identifies StreetImage (local integer id, SHA-256 content key). ImageMetadata and EPSG:4326 CameraPose live on images. ProcessingJob state and attempts share its row. results are content-addressed Observations in one immutable pipeline namespace. matches holds geographic associations independently of model confidence. Missing pose fields are null. Existing Segment plus infrastructure_tags represents RoadSegment or SidewalkSegment. GraphNode with three or more distinct neighbours denotes an Intersection. Existing Evidence, RobotProfile, ScoreResult (CompatibilityAssessment) and RouteResult retain their contracts. Offline image cues are never verified Evidence. See docs/FOUNDATION.md.

### Intake preflight v1
Aggregate JSON keys version, limit, decision, issues and, for inspected samples, counts and geography. No paths or GPS values in the aggregate output. A location conflict preserves exif_pose and manifest_pose in local ImageMetadata and sets the effective coordinates to null. An unresolved conflict never contributes to the locations R-tree or receives an automatic match.

### Association review reasons
The private image response and preflight return review_reasons as a list of codes per camera and aggregate counts per sample respectively. The codes describe the automatic geographic comparison, not model confidence or the validity of a manual selection. No compatibility or routing inputs change.

### Optional panorama observations
The pipeline fingerprint includes panorama projection, field of view, output size and angular step. Each content result stores six independent views keyed by relative yaw. The overview contains no merged model cues. The private image response adds angles and yaw. Invalid requested angles return 422. Association remains ambiguous or unmatched until human review. Previews require explicit derivative rights.

### Optional filename coordinates

The private inventory can retain filename_pose (Pose, EPSG:4326), filename_status (axis order or rejection reason) and filename_gap_m (review distance). The original name itself can contain sensitive location information. Keep paths and inventories private. Only the aggregate names report is intended for sharing. Filename coordinates are imported camera metadata. They do not establish accuracy, heading, side, capture time or passability.

The explicit filename_order is part of the pipeline hash. With this option a rejected pair suppresses positioning even if other metadata exists. Accepted pairs fill missing positions only. EXIF and manifest conflicts remain unresolved. A difference from either known position exceeding the larger of 10 m and its reported accuracy triggers review and clears the effective pose. Original evidence is retained.

### Private profile replay
GET /v1/lake with region, segment and optional profile_id retains the existing loopback and permission guards. profile_review contains the selected profile thresholds and physical_status unknown. Each sampled item includes distinct labels across its views, most recent inferred_at, checks and terrain_flags. See docs/TRAVERSABILITY_MODEL.md. RobotProfile.mobility is optional metadata.

### Route ranking extension
Alternative ranking accepts balanced, distance, risk and coverage. New policies change search_cost, preserve baseline cost, apply the same strict gates and explicitly expose unverified distance. See docs/TRAVERSABILITY_MODEL.md.

### Private sidewalk review index v1

The additive table sidewalk_index_v1 stores one row per image keyed to its SHA. Each cue includes relative yaw (null for a normal frame), optional SegFormer identity, revision, inferred_at, pixel fraction, uncalibrated mean confidence and separate human review with review time. A stale digest is ignored. The CLI only writes the index and append-only events. No semantic neighbors, graph edits, score changes or metric measurements are involved.

GET /v1/lake?region=...&layer=sidewalks reuses the opt-in local access checks and returns at most 100 camera points with truncated, manual_only, needs_backfill and routing_evidence=false. The viewport intersects the pack bbox. Only completed cameras with a current active cue, no segment and unmatched or ambiguous status qualify. A tentative candidate with an assigned segment is excluded. The filter runs before the point cap. The image detail response includes sidewalk_cues, including suppressed views, so conflicting evidence remains inspectable. Missing inference output is not negative evidence. There is no public HTTP write route.

### Private filename inventory

Only the explicit local coverage launcher advertises `filename_inventory: true` in GET /v1/profiles. GET /v1/local/coverage requires a loopback client and host, X-RobotReady-Local set to 1, no forwarding headers and same-origin browser requests. The public demo has no such route. Responses are private and no-store. Client paths are never accepted. The temporary SQLite database holds coordinates, multiplicities and the spatial index. Its files may use local temporary storage until closed.

* west/south/east/north in WGS84 filter points inclusively. Global counts, bounds, scanned_at (UTC scan completion), failed (latest refresh failed), interval (seconds), order and version describe one completed snapshot. counts.images counts supported suffixes. counts.accepted counts parsed names. repeated equals accepted minus unique coordinates. No pixel, hash or date validation occurs.
* Up to 400 points return exact coordinates. Larger windows use a 16 by 12 grid with possible extra boundary cells. Multi-location cells have null id and an unweighted mean of distinct coordinates. files counts all accepted names in that cell. A cluster center is never a camera.
* Query point and version together to request up to eight neighbors within radius (1–150 m, default 35). A stale version returns 409. IDs are snapshot-local. Dense windows scan a bounded subset of 512 other positions and set dense, so the actual nearest can be absent. more indicates additional in-radius results among the scanned rows. Distances are spherical. Initial bearing is clockwise from geographic north and withheld below one metre. Heading and sequence stay null. No capture timestamp, sidewalk identity, robot assessment or routing evidence is derived.

A multi-location cell additionally carries bounds [west, south, east, north] of its constituent positions in the queried window. The UI uses the bounds for zooming only. Cluster labels count distinct positions. Overlapping files with equal coordinates can make this count smaller than the file count.

### Contextual street layer

The optional regional street bundle has a version 1 manifest at /assets/streets.json. Each cell under /assets/atlas/streets/ contains arrays of [run key, display class, name, Leaflet points]. Classes 0 through 2 represent major roads, local streets and detail ways. Classes 3 and 4 represent waterways and place labels. Points use [lat,lon]. Names and geometry are imported OSM context only. A rendered way supplies no walkability, access, metric measurements or eligibility for routing. Street cells never enter the robot, evidence, analytics or route APIs.

The private coverage snapshot adds pilots.inside (union), outside, overlap (two or more inclusive boxes), regions (counts per box) and target (null or the most populated outside 0.01 degree cell with count and WGS84 bounds). The counts describe all distinct accepted coordinates regardless of viewport. No segment assignments are inferred.

#### Private street context for saved panorama trials

Only the opt-in local street review launcher joins completed camera IDs and unchanged serialized poses to display geometry in memory. The private lake viewport adds optional `street_count` (null for incomplete cells). Image detail adds optional `streets` with radius_m, count, incomplete, candidates, assigned=false and routing_evidence=false. Candidates contain way (OSM way ID as text), name (possibly empty), distance_m and line (nearest display run, [lat,lon]). Count includes all distinct ways within 25 m. The nearest five are returned. Overlapping level-20 cells and split runs are deduplicated by way ID. Classes 0 and 1 include major and local streets including pedestrian streets. Class 2 mixes footways and service roads and is omitted. Distances use a local tangent plane and rounded OSM display coordinates. This is a search radius, independent of GPS accuracy. No updates to matches, sidewalk reviews, scoring or routing are permitted from this context.

#### Local human review of individual panorama directions

Explicit offline note mode adds reviewed_views to visible cameras and annotation.version plus annotation.notes keyed by relative yaw to camera detail. The local-only POST /v1/lake/street-notes?region=… requires the same origin, private lake guard, current permissions, a stored angle and a local preview. A request contains image, yaw, opaque version, last revision (initially 0), decision (visible, not_visible, uncertain or reset), optional displayed OSM way ID and optional compass side. The side describes a human interpretation of a visible sidewalk relative to a selected street on a north-up map. It is never inferred from image left/right. Incomplete context prohibits street selection. No selection or unknown side is null. A changed snapshot or conflicting revision returns 409.

Local SQLite history is append-only. Revisions include an automatic UTC timestamp. The version binds image ID, content digest, serialized pose, pipeline and displayed candidates including map source hash. Reset is an event. The latest event per version and angle controls progress. Never feed these notes into sidewalk_index_v1, matches, model outputs, routing or certification. One human note is not a verified measurement.

#### Private trial report v1

In the explicit note launcher, a guarded GET to /v1/lake with region and review_report=true returns summary and a separate private queue. Bounds and viewport filters do not restrict this full saved trial. The report covers up to 100 completed camera records. It uses the current image, pose, pipeline and map context version and the most recent non-reset state per direction. A latest reset suppresses earlier decisions. It reads local result metadata, checks derivative existence for suggestions, and performs no inference or updates.

Only summary is exported as street-review-v1. Groups count cameras with one or more active notes. Other counts use camera angles, which may overlap. Nearest-way categories are mutually exclusive in order of incomplete/empty result, single candidate, uncertain judgment, no chosen way, tied first two displayed distances, same OSM way, different OSM way. Agreement is same / (same + different) or null if the denominator is zero. Sidewalk cue counts separately compare the stored real SegFormer summary with explicit visible/not_visible notes, excluding uncertain notes and missing summaries. Missing or unrecognized models never count as negative predictions. Queue entries contain private image IDs and relative yaw for navigation only. Neither output affects routing, assignments, or robot scores.

The private review response also has a separate `revisit` list of image, yaw and candidate count for current multiple-candidate notes with a definite visibility decision and no way selected. Only available previews get links. The list stays accessible after the first camera targets are met. It is excluded from street-review-v1 downloads. The focused editor preserves the original visibility decision, writes no compass side and uses the existing revision and version checks. Canceling writes nothing. The agreement denominator still excludes displayed ties.

### Private archive street coverage v1

Only a single-scan inventory with `--streets` adds `streets` to the guarded local coverage endpoint. Distinct filename coordinates are counted once. No image metadata, AI outputs or review votes are read. The search uses the existing tangent-plane distance and 25 m radius against level 0/1 OSM display polylines. Count distinct way IDs across runs and adjacent tiles. Any required incomplete detail cell overrides all other results with `missing`. Otherwise zero, one and two or more IDs yield `none`, `single` and `multiple`. Different IDs may refer to the same named street.

The optional `street` query defaults to `all` and filters before point clustering. A group filter without an audit returns 409. Group counts and bounds cover the entire snapshot. The `outside` subtotal counts positions outside the union of pilot rectangles. Single pins carry the group key. Clusters and neighbor queries do not infer a shared category. No way is assigned. The local download `street-coverage-v1` contains only schema, OSM attribution, optional source SHA-256, radius, location count, group counts and outside subtotals, and false flags for pixel reads, assignment and routing evidence. Bounds and individual records remain private.

### Private archive stratified sample plan v1

Only a single-scan inventory with `--streets --sample N` (`1..1000`, optional `--sample-seed`, default `robotready-sample-v1`) adds `sample` to the guarded local coverage endpoint. Selection uses distinct filename coordinates and street-audit results already computed in the temporary SQLite index. No image bytes are read, no archive is sorted in memory, and no AI or routing job is queued. Existing `panorama_trial.sample()` 5/100 trials and local notes remain unchanged.

The selector partitions locations into 8 canonical strata formed by pilot-union membership (`inside` or `outside`, marking each overlapping pilot location once) crossed with the 4 street-audit groups (`single`, `multiple`, `none`, `missing`). Spatial spread uses `0.01°` WGS84 degree cells (`equal_area_cells=false`; degree cells are not equal-area square metres). Stratum quotas use equal-target water-filling (`equal_stratum_waterfill`): every non-empty stratum receives an equal share up to its candidate count, and surplus from smaller strata redistributes to remaining strata so total selected equals `min(budget, unique)`. Within each stratum, cells are ranked deterministically with SHA-256 over method, seed, stratum, and cell index, then allocated round-robin so distinct cells are visited before any cell is exhausted. Within each selected cell-stratum bucket, points are retained with bounded max-heaps using SHA-256 over method, seed, and canonical normalized `(lat, lon)` float representation — independent of SQLite row IDs, directory order, drive/path prefixes, trailing zeros, and `PYTHONHASHSEED`.

The optional `sampled` query parameter defaults to `false` and filters `points.sampled=1` before viewport clustering; requesting `sampled=true` without a sample plan returns 409. Single pins carry `sampled: true` when selected; multi-location clusters omit `sampled` and `street`. The coordinate-free download `RobotReady-orneklem-plani.json` (`sample-plan-v1`, matching `sample_plan.export_summary`) uses an explicit allowlist containing only schema, method, allocation rule, `cell_deg`, `equal_area_cells=false`, seed, budget, locations, selected, candidate/selected unique cell counts, OSM attribution, optional `source_sha256`, `radius_m`, per-stratum aggregate counts, `empty_strata`, `missing_map_locations`, `missing_map_selected`, and false flags for `pixels_read`, `assigned`, `routing_evidence`, `queued_for_ai`, and `direct_city_projection_valid`. Private `bounds`, coordinates, cell indices, paths, filenames, and point IDs are never exported. Because non-empty strata may be oversampled relative to the archive, stratum rates must not be projected directly onto city-wide proportions.

### Private archive sample subset audit v1

`robotready.sample_audit` (`sample-audit-v1`, method `stratified-subset-audit-v1`) resolves stratified sample coordinates deterministically back to candidate files and computes representation, geographic diversity, control-group overlap, and optional permission-gated file/header diagnostics without running AI inference or modifying existing trial artifacts.

- **Control group isolation:** When `filename_order` is `lat-lon`, `panorama_trial.sample(root, 100)` is read (never modified) as the independent 100-camera control group. With `--exclude-control` (`exclude_ids` in `sample_plan.select()`), control-group coordinates are removed from both Pass 1 and Pass 2 sampling pools and `control_group.overlap_locations == 0`.
- **Deterministic file resolution:** A single streaming filename pass chooses the smallest `(SHA-256(relative_posix_path), relative_posix_path)` per selected coordinate in `O(budget)` memory and counts additional files at identical coordinates (`duplicate_coord_files`).
- **Representation and diversity:** Reports per-stratum `archive_candidates`, `archive_share`, `control_locations`, `sample_selected`, `sample_share`, `oversampling_factor`, `archive_cells`, and `sample_cells`, plus `cell_coverage_ratio`, `max_per_cell`, `median_per_cell`, and Shannon evenness (`cell_evenness`, `stratum_evenness`; `null` when fewer than 2 non-empty bins). Cells remain `0.01°` WGS84 degree cells (`equal_area_cells=false`).
- **Permission-gated header audit:** Image files are never opened unless `--inspect-headers` is passed **and** a valid `Rights` document (`local_processing=true`, exact matching absolute `source_root`) is verified first. Header inspection reuses the 16K-safe `inspect_image(..., trial=True)` reader and `reconcile_name()` to count formats, readability errors, duplicate content hashes, orientation flags (`5–8`), and EXIF-vs-filename location conflicts (`> 10 m`), with `ai_ran=false` and zero persisted thumbnails or databases.
- **Privacy boundaries:** `export_audit()` uses an explicit allowlist omitting coordinates, `bounds`, cell indices, filenames, paths, content hashes, and point IDs. Optional `--private-manifest` refuses symlink destinations and any path inside/overlapping `source_root`, writes only relative paths (`private_local_only=true`, `do_not_commit=true`), and stays strictly separate from `sample-audit-v1`.

### Lake relocation and model-version isolation

`python -m robotready.lake relocate --source NEW --home LAKE [--metadata NEW_META]` rebinds `config.source` and `config.metadata` inside an existing `index.sqlite` under the exclusive non-blocking `store.lock(home)` without losing completed results or manual reviews. Relocation refuses to mutate the database unless:

- `new_source`, `new_metadata`, and `home` remain disjoint, outside Git, and free of unsafe symlinks/hardlinks.
- `new_rights` matches the stored permission scope on every field except `source_root` (`source`, `license`, `authorization`, `local_processing`, `previews`, `inference`) and binds to `new_source` when `source_root` was used or detached metadata is supplied.
- The recomputed `pipeline` dictionary and SHA-256 `hash` (region, network digest, mode, device, model revisions, weights, overlays, panorama spec, filename order) match the stored configuration exactly. A model version change always requires a fresh lake; `trial_cache.seed()` refuses cross-revision imports and `street_notes.version()` isolates prior notes under the previous pipeline hash.
- Every indexed file with a stored SHA-256 digest exists at `new_source` (non-symlink, inside root) and matches its content digest verbatim.

Any `state='running'` rows from a prior crash are reset to `pending` with `attempts=max(0, attempts-1)`. Returned CLI JSON and `events` rows (`action='relocate'`) record only `verified_files`, `pipeline_hash`, state counts, and unique results — never absolute paths or filenames.

### Reference set and conservative association evaluation v1

`robotready.lake.reference_set` and CLI `python -m robotready.reference_eval` define a strict, zero-AI benchmark format (`reference-set-v1`) and coordinate-free evaluator (`reference-eval-v1`, method `conservative-association-eval-v1`) for hard urban geometry cases (`parallel_streets`, `intersection`, `opposite_sidewalk`, and `single_street` control cases).

- **Strict origin separation:** Every `ReferenceSet` and `ReferenceCase` declares `data_origin` (`human_verified` or `synthetic_fixture`). Mixing both origins in one set is rejected. `human_verified` sets must stay `private_local_only=true`, require timezone-aware `verified_at` timestamps on every record, and remain outside Git and source directories.
- **No fabricated heading or chronological tracks:** `chronological_track_inferred` is locked to `false`. Each case is evaluated independently in deterministic `case_id` order; adjacent camera positions and `captured` timestamps never synthesize heading or drive direction.
- **Abstention invariants:** `expected_action="match"` is rejected for `360°` panoramas, missing coordinates, missing `heading`, missing or `> 10 m` `accuracy_m`, ambiguous categories (`parallel_streets`, `intersection`, `opposite_sidewalk`), or non-empty `expected_flags`. Relative `yaw` does not imply a compass street side; `expected_side` (`N`..`NW`) requires `expected_way` and `expected_sidewalk="visible"`.
- **Conservative evaluation metrics:** Evaluates `Region.associate(pose)` and `spatial.reasons(...)` (plus optional read-only 25 m `street_context.lookup()` excluding 0.1 m displayed ties, with `assigned=false` and `routing_evidence=false`). Reports `correct_abstentions`, `false_auto_assignments`, `correct_matches`, `wrong_segment_matches`, `missed_matches`, `false_associations`, `heading_missing_auto_assigned`, `panorama_auto_assigned`, per-category buckets, and flag checks. `--fail-on-false-auto` exits with status `2` when `false_associations > 0`.
- **Draft export and privacy allowlist:** `export-notes` reads an existing local `surface-100-v1` trial and `street-notes-v1.sqlite` read-only (blocked under `ROBOTREADY_PUBLIC_DEMO=1`, refusing symlinks, `.git` trees, `source_root`, and `trial_folder`, writing `0o600` on POSIX), keeps `heading=null`, `panorama=true`, `expected_action="abstain"`, and `expected_flags=[]`, skips `reset` notes, and marks categories provisionally for manual confirmation. `export_report()` emits an explicit allowlist omitting `case_id`, coordinates, `pose`, `expected_segment`, `expected_way`, `reviewer_note`, `notes`, `verified_at`, filenames, and paths.

### Regional OSM pedestrian topology and parallel-edge audit v1

`robotready.providers.geo.topology` and CLI `python -m robotready.network_audit` define a deterministic, zero-AI, zero-network regional merge and topology verification format (`network-topology-v1`, method `regional-osm-topology-audit-v1`).

- **Canonical pedestrian filtering:** `is_pedestrian_or_sidewalk_candidate_way(tags)` lives in `osm_importer.py` (re-exported from `city.py`). It keeps explicit pedestrian ways (`footway`, `pedestrian`, `path`, `living_street`, `steps`), cycleways with explicit pedestrian permission and unrestricted access, and non-motorway roads carrying unmapped `sidewalk=*` tags (`sidewalk != "separate"`). `filter_pedestrian_elements()` classifies every excluded way (`area_polygons`, `motor_only_roads`, `cycleway_without_foot`, `sidewalk_separate_roads`, `restricted_roads`, `bare_vehicle_roads`, `other_non_highway`) with `display_lines_promoted=0`.
- **Lossless multi-pack merge:** `merge_osm_extracts()` deduplicates OSM nodes and ways by integer ID, enforces coordinate equality within `1e-7°`, rejects conflicting overlapping node tags or way node lists/tags (preventing mixed-snapshot merges), counts `shared_nodes`, `shared_ways`, and `cross_boundary_ways`, stitches cross-boundary node pairs without renumbering, and never bridges missing nodes (`invented_bridges=0`, `display_converted_to_pedestrian=false`). Existing committed `data/osm/atlas/*.meta` packs remain untouched so `pilot_coverage()` unions do not change.
- **Integrity gate and parallel-edge metrics:** `audit_topology()` flags `duplicate_segment_ids`, `self_loops`, `non_positive_lengths`, `missing_endpoint_nodes`, `bare_vehicle_roads_in_graph`, `sidewalk_separate_roads_in_graph`, `centerline_with_road_width_in_graph`, and `centerline_marked_compatible`; `integrity.passed` requires all eight to be `0`. It reports connected components, exploratory non-blocked SCCs, junctions (`>= 3` unique neighbors), dead ends (`1` unique neighbor), topological multi-edges (same unordered node pair), and spatially parallel corridors (`<= 20.0 m`, bearing delta `<= 25.0°`, excluding shared-endpoint and same-way pairs) separately for dedicated footways vs centerline-near-footway overlaps. `map_city.py` runs this gate before writing any new pack. `--strict-integrity` exits `2` on failure.


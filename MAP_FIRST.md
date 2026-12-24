# Map-first Studio

Baseline on integration/v0.5-unified-core at 0586a30 passed 163 Python tests with real models enabled and four web contracts. The existing SVG diagram uses dataset coordinates. It has no national map, municipal search or geographic route picking. Keep that analysis surface at /studio and share its decision and vision APIs.

## Rebuild the offline data

The Eskişehir network and contextual data in data/osm/atlas, and centre coordinates in web/src/atlas/tr.json, are derived from [© OpenStreetMap contributors](https://openstreetmap.org/copyright) under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Redistribute with attribution and the same database licence. The files themselves are the machine-readable extracts. Geofabrik Türkiye 261216 SHA256 530e3f1b8020b9352d22ada024c8a17694997765d901a30d4913a13c1762b089, verified against the published MD5. No contributor metadata, personal contact fields or imagery included.

Use the backend environment with optional osmium and shapely installed, from repository root on Linux. Supply the named PBF locally. Reuse the last command with a new osm_city_ slug, province name matching the overview, source and bounding box to add a city. Restart FastAPI. Packs are public, including in demo mode. Only publish permitted data.

```sh
osmconvert turkey-261216.osm.pbf -b=30.46,39.73,30.58,39.82 --drop-author --drop-version --drop-relations -o=esk.osm.pbf
export PYTHONPATH=backend
python scripts/map_city.py esk.osm.pbf osm_city_eskisehir Eskişehir https://download.geofabrik.de/europe/turkey/turkey-261216.osm.pbf 30.495 39.754 30.547 39.795
```

The overview uses public-domain [Natural Earth](https://www.naturalearthdata.com/) data. In a separate input directory save the [10m GeoJSON](https://github.com/nvkelso/natural-earth-vector/tree/master/geojson) layers ne_10m_admin_0_countries, ne_10m_admin_1_states_provinces_lines, ne_10m_admin_1_states_provinces, ne_10m_lakes and ne_10m_roads as countries.geojson, lines.geojson, admin_1_states_provinces.geojson, lakes.geojson and roads.geojson respectively. Save https://naturalearth.s3.amazonaws.com/50m_raster/SR_50M.zip as sr.zip. Run python scripts/map_overview.py INPUT then python scripts/map_centers.py turkey-261216.osm.pbf INPUT/admin_1_states_provinces.geojson. Approximate province labels and district focus points use matching places and nearest provinces. Names and membership may be incomplete or ambiguous near borders. Relief is illustrative and never used to infer slope.

## Limits

Only whole OSM ways within the pilot envelope are retained. Area polygons are excluded from routing. A sidewalk tag on a street gives a candidate centreline. A pedestrian way remains mapped geometry. Neither is a verified sidewalk measurement. Missing links can fragment the graph. Address search uses named ways and explicit address tags within the pack. Independent city packs are capped at 5,000 edges to bound rendering and path enumeration. Larger networks require tiling and cross-tile routing. The API uses the existing RTree for envelope queries. No city-wide validation or operational safety claim. Height is scenario metadata only, with overhead clearance unevaluated.

## Map contract

GET /v1/map/cities lists the public pack metadata. GET /v1/map/context takes dataset_id and returns drawing paths and a bounded search dictionary. GET /v1/map/network takes dataset_id and profile_id, with optional west, south, east, north envelope filters in decimal degrees. Its compact path points and all display assets are Leaflet [latitude, longitude]. The canonical API retains GeoJSON [longitude, latitude]. The inspector uses GET /v1/segments/{id}/assessment. Existing route endpoints use the same dataset ID.

The display layer is separate from the canonical hard-check status. Red means blocked. Yellow flags a hard threshold straddled by an uncertainty interval or an otherwise compatible assessment with uncertainty exposed. Gray means remaining unknowns. Green requires compatibility without that flag. The decision fraction is (compatible + blocked) / all. The compatible fraction uses only decided edges and stays undefined at zero decisions. Soft-score coverage is the mean criterion-weight coverage returned by the engine. Neither quantity estimates statistical confidence.

Viewport and box summaries count whole edges by envelope centre, including hidden layers. Routing remains on the full pilot graph. Origin and destination snap to visible network nodes within 80 metres. No path is invented between disconnected components. With no observed obstruction clearance the strict example correctly has no solution. In exploration the drawn candidates are unverified and energy is a linear user scenario. No scale is inferred from image content.

## Additional pilot layers

See [source comparison and candidate examples](MAP_SOURCES_TR.md). The current extract adds six cycleways with explicit pedestrian access, 128 edges and 4.350 km. Total mapped length is now 45.239 km, including 7.652 km of survey leads for the narrow profile. These lengths overlap. The candidate flag never changes status. Shared-path traffic remains unverified. The Copernicus DSM overlay is independent of route eligibility and sourced separately in data/manifests/eskisehir_dsm.json.

## Named partitions

For a second local region run from repo root using the same licensed Geofabrik extract described above (cropped esk.osm.pbf SHA-256 e5df4c7b89a912ecc6bed05f857e141f38ef5745636ff04c77ca5d076a0db8a2):

    PYTHONPATH=backend python scripts/map_city.py esk.osm.pbf osm_city_eskisehir_sazova Eskişehir https://download.geofabrik.de/europe/turkey/turkey-261216.osm.pbf 30.465 39.758 30.487 39.776 --region Sazova

The legacy whole-way rule applies to unnamed builds. Named packs keep original adjacency and indices of interior pairs on partially covered ways. Missing nodes are never joined, boundary arcs with only one endpoint in the region remain excluded. The context backdrop only draws whole features. Use node-before-way sorted PBF. Spatial memory is bounded by the selected region and the current way. Each pack must fit the existing 5000-edge cap. The regional selector switches one pack at a time and preserves the selection on profile changes. The two Eskişehir windows are disjoint. Routing and analytics do not span them. Sazova contains 1494 edges and 151 graph junctions. With narrow_robot_v1 this snapshot has 1492 unknown and 2 blocked, zero confirmed passes. Data © OpenStreetMap contributors, ODbL 1.0 as above.

### Eskişehir northern pilot

Reuse the same hashed crop and ODbL attribution above.

    PYTHONPATH=backend python scripts/map_city.py esk.osm.pbf osm_city_eskisehir_kuzey Eskişehir https://download.geofabrik.de/europe/turkey/turkey-261216.osm.pbf 30.49 39.793 30.515 39.806 --region "Kuzey pilotu"

This third pack overlaps the central pilot slightly. Never sum pack counts as independent coverage. It has 214 network segments and 8,825 context features. Streets in the background remain separate from pedestrian geometry. A camera inside the bbox may have no eligible nearby edge. Keep unmatched observations for review. Names report counts may include the same camera in multiple pack windows.

## Regional street background

The ZIP can carry an independent, offline street layer. The geographic extent of a robot pilot remains unchanged when the user zooms or changes backgrounds. Standard source builds with no cells retain the old cartography and offer the opt-in online background. An empty manifest is valid. Generated cells and PBF inputs stay outside Git.

For the Eskişehir release use the same Geofabrik Türkiye source and SHA256 documented above. The rectangular extract includes surrounding areas, not an administrative boundary. Roads are only as complete as the source. No claim of full province coverage. Data and derived street cells © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The unencrypted JSON files under web/dist/assets/atlas/streets in the package are the machine-readable derivative database. Keep attribution and these licensing terms with redistributions.

Use osmconvert 0.8.10 and the optional osmium 4.4.0 dependency. Run from the root on a new checkout, with the Python environment active. The generator uses a node lookup sized to the selected region. Only supply regional, public OSM data with nodes before ways. Never point it at an imagery archive or an unfiltered national extract.

```sh
osmconvert turkey-261216.osm.pbf -b=29.75,38.85,32.1,40.4 --drop-author --drop-version --drop-relations -o=eskisehir-area.osm.pbf
python scripts/map_streets.py eskisehir-area.osm.pbf web/src/atlas/streets
(cd web && npm ci && npm run build)
# To assemble a distributable ZIP from the committed sources
python scripts/package_studio.py release --streets-pbf eskisehir-area.osm.pbf
```

The destination must be new to avoid mixing snapshots. A release build independently regenerates the layer in staging. A regular web rebuild from Git without the optional assets will omit the regional layer. For the prebuilt ZIP use the included web/dist directly.

- Zoom 8 to below 11 uses broad cells of 0.5 degrees with the major network. From 11, finer cells of 0.125 degrees add local streets and place names. From 14, 0.05 degree cells also carry service ways, paths, tracks, steps and cycleways. The browser reads cells intersecting the viewport, retains up to 60 cached cells and ignores stale requests. Line runs are split at missing nodes and after 48 vertices with one shared endpoint. At cell boundaries the renderer deduplicates by way and run number.
- The added background layers do not add addresses to search, assign photos, identify sidewalk sides or extend the routing graph. The existing three pilot selections remain independent.
- The opt-in raster background uses the [standard OSM tile service](https://operations.osmfoundation.org/policies/tiles/) in the browser. No bulk downloads, proxy or offline cache seeding. Keep browser caching, attribution and Referer enabled. This is for light interactive local use. For a busy public deployment use an appropriately provisioned provider. Tile errors revert to local drawing. The browser test uses intercepted requests only.
- Validation from repository root with Playwright and Chromium after a regional build uses `python web/tests/street_browser.py` and `python web/tests/coverage_browser.py`. The first requires a street bundle covering Eskişehir. The tests use temporary synthetic filenames and support CHROMIUM and BACKEND_PYTHON environment overrides.

The Eskişehir regional trial crop has SHA256 c8748ee0b492a1f57f7726f4fd572b9b12a9c1a790ce16dff5c68490b7fdd644. It produced 1,709 display cells, 9,212 major, 37,477 local and 24,482 detailed highway ways. The 71,171 retained way records include adjacent areas outside the city and are not pedestrian assessment units.

## Regional topology audit and multi-pack merge

Display street cells under `web/src/atlas/streets` remain strictly visual and are never promoted to pedestrian routing edges. To inspect a packaged pilot extract, merge overlapping pilot packs without adding a new overlapping `.meta` entry under `data/osm/atlas/`, or check a raw OSM element JSON file from `backend`:

```sh
python -m robotready.network_audit inspect --pack osm_city_eskisehir --strict-integrity
python -m robotready.network_audit merge --packs osm_city_eskisehir osm_city_eskisehir_kuzey osm_city_eskisehir_sazova --strict-integrity
python -m robotready.network_audit audit-file --file extract.json --pedestrian-only --strict-integrity
```

`scripts/map_city.py` runs the same `audit_topology()` integrity gate before writing any new city pack and aborts if bare vehicle roads, `sidewalk=separate` carriageways, carriageway widths, or invalid topology appear.


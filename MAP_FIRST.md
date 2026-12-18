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

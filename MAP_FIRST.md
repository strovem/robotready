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

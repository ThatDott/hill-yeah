# Data and Pipeline Reference

Data sources, cache schemas, DEM processing, hill-penalty settings, routing baselines, and landmarks.

## Data

| Data | Source | Where |
|---|---|---|
| Raw road network | OpenStreetMap via OSMnx; query and download date in the JSON sidecar | `data/raw/mintal_running_raw.graphml` and `data/raw/mintal_running_raw.json` |
| Processed road network | Raw graph plus DEM elevations and edge grades | `data/processed/<area>_<activity>.graphml` |
| Elevation | Mapzen Terrain Tiles / Tilezen Skadi tile N07E125, SRTM-derived 1 arc-second grid; provenance and download date in the JSON sidecar | `data/raw/dem_N07E125.tif` (not committed) |
| Toy network | hand-built, fictional roads near Mintal | `data/toy/toy_mintal.json` |
| Landmarks | 26 Google Earth placemarks chosen by the team (Lipadas River, UP Mindanao campus, central Mintal, Bago Aplaya coast) + nearest-node snapshot | `data/processed/landmarks.json` |

## Processed and toy data schema

Raw and processed caches use explicit JSON/GraphML schemas. `config.RAW_CACHE_SCHEMA`
and `config.PROCESSED_CACHE_SCHEMA` are currently `1`; sidecars and loaders reject
unsupported versions.

The processed GraphML (`data/processed/<area>_<activity>.graphml`) is a
`networkx.MultiDiGraph` with these node attributes:

- `x`, `y`: longitude/latitude in WGS84 (JSON/GraphML float)
- `elevation`: elevation in metres (float)
- `elevation_filled`: whether interpolation supplied the elevation (boolean)
- `elevation_source`: `dem` or `interpolated` (string)

This is the graph contract after preprocessing. `load_toy_graph()` returns the same
directed multigraph structure with coordinates and source elevations, but toy edge
elevation metrics are only available after `prepare_graph()` fills elevations and
computes rise and grade. Raw OSM graphs are likewise not guaranteed to have those
prepared metrics.

Every prepared edge has these routing attributes:

- `length`, `distance_m`: horizontal edge length in metres (float)
- `rise`: directed elevation change `elevation[v] - elevation[u]` in metres (float)
- `grade`: grade clipped to `config.GRADE_CLIP` (float)

Additional preprocessing fields are:

- `grade_raw`: unclipped directed rise/distance ratio (float)
- `grade_clipped`: whether the raw grade was clipped (boolean)

OSMnx graphs are `MultiDiGraph`s, so multiple directed edges may connect the same
nodes. Routing treats those as alternatives and chooses by the active edge-cost
function; analysis helpers in `src.graph_builder` can return all edge options, select
the minimum-weight edge for each path hop, or sum the shortest parallel-edge lengths.
Nearest-node lookup uses the node `y` (latitude) and `x` (longitude) coordinates.
Optional OSMnx edge `geometry` is preserved as-is during preprocessing; the toy fixture
does not provide geometry.

The matching `data/processed/<area>_<activity>.json` report stores `schema_version`,
node/edge counts, fill and removal counts, distance fallbacks, grade anomalies,
raw-network provenance, DEM provenance, and processed-graph route-pair validation.
`load_processed()` restores the numeric and boolean types and validates the graph.

The toy JSON (`data/toy/toy_mintal.json`) is schema version `1`. It contains
`nodes` (`id`, `x`, `y`, `elevation`) and directed `edges` (`u`, `v`, `length`,
`bidirectional`). `load_toy_graph()` converts it to the same `MultiDiGraph` node/edge
shape used for routing. The `F1`–`F2`–`F3` `flat_section` is a fixture of low-gradient
edges (`grade_limit: 0.02`) with missing elevation deliberately used at node `N` to
exercise interpolation in preprocessing tests. The fixture requires no downloads or
OSMnx access.

## Hill-penalty settings

The edge cost uses `p = max(grade, 0)`: only uphill edges are penalized, and cost is never
below edge length. `w` is how many extra flat metres one metre of climb is worth.
`config.HILL_WEIGHTS` defines three fixed settings: `distance_only` (0), `low` (1), and
`high` (5). An edge with a missing or invalid `grade` raises `ValueError`.

## Routing baselines

`src/baseline.py` provides `dijkstra_route` (NetworkX) and `ucs_route` (our own) for any
edge-cost function, and `shortest_distance_route` for the shortest route by length. Each
returns a `SearchResult` with `path`, `cost`, `expanded`, and `runtime_s`.

`expanded` counts nodes that were popped and had their outgoing edges relaxed; the target
and dead ends are not counted. An unreachable target gives `path=None` and `cost=inf`. An
unknown node, wrong graph type, or invalid edge cost raises `ValueError`.

## Raw OSM cache

`python -m src.data_loader mintal running --raw-only` calls
`osmnx.graph_from_bbox` on the box `(125.440624, 7.035581, 125.540935, 7.097582)`
(west, south, east, north), with `network_type="walk"` and the running
highway filter from `config.CUSTOM_FILTERS` (footpaths, paths, pedestrian and
residential roads, local connectors, and major roads up to `trunk`, so MacArthur
Highway and Davao-Bukidnon Road are included; there are no motorways in the area).

The whole box timed out on the public Overpass server, so `config.STUDY_AREAS["mintal"]`
sets `"tiles": 2`: `split_bbox()` cuts the box into west and east strips that overlap by
`config.TILE_OVERLAP_M` (300 m). Each strip is downloaded unsimplified, the strips are
joined on their shared OSM node ids (`networkx.compose_all`), and the result is simplified
once and reduced to its largest connected component. The overlap means a road crossing the
seam is downloaded whole, so it joins up instead of being cut (the graph is one connected
component). The tile boxes are recorded in the sidecar's
`query.tiles`.
Running is the only supported activity.

The GraphML file is the raw cache; the JSON sidecar records the exact query,
UTC download date, study-area boundary, node/edge counts, and validation report.
`data_loader.load_raw_network("mintal", "running")` reloads it offline. The cache
is reused unless the stored schema/query differs from `config.py`; `--refresh`
forces a new download. Validation fails on an empty graph or any landmark more
than `config.LANDMARK_SNAP_MAX_M` from its nearest node, and reports reachability
of the named route pairs.

## Elevation DEM

`python -m src.dem` downloads
`https://elevation-tiles-prod.s3.amazonaws.com/skadi/N07/N07E125.hgt.gz` from the
public Mapzen Terrain Tiles (Tilezen) dataset, verifies the 3601 × 3601 int16 HGT grid,
and writes `data/raw/dem_N07E125.tif` in EPSG:4326. Use `--force` to re-download. The
sidecar `data/raw/dem_N07E125.json` records the source URL, UTC download date,
SHA-256 checksums, bounds, resolution, nodata value, and vertical datum (EGM96). The DEM
binary is git-ignored.

Skadi is an SRTMGL1-style global DEM compiled from open sources; at Mintal its 1
arc-second grid is about 30 m per cell. It cannot resolve individual stairs, bridges,
short paths, or narrow ridges, and short edges (< `config.MIN_RELIABLE_EDGE_M`) produce
unreliable grades. The 2016 compilation is static, and voids/nodata are handled by the
fallback below rather than treated as zero elevation.

`python -m src.data_loader mintal running` samples the DEM at every node, fills missing
elevations from the mean of already-valid neighbours over up to five passes, and removes
only nodes that cannot be filled. Every remaining node stores `elevation`,
`elevation_filled`, and `elevation_source`; every edge stores `length` (horizontal
metres), `distance_m`, `rise`, `grade_raw`, and `grade` (clipped to
`config.GRADE_CLIP`). The 0.30 cap is a conservative noise guard for 30 m DEM sampling:
unclipped grades up to 45% are recorded as anomalies in the report, and values beyond
the cap are clipped so one bad raster cell cannot dominate route cost. The full report,
including filled/removed nodes, distance fallbacks, clipped edges, anomalies, and
post-processing route-pair connectivity, is written to
`data/processed/<area>_<activity>.json` beside the processed graph.

Processed GraphML files are git-ignored and are rebuilt from the cached raw graph plus
the DEM. `load_processed()` restores numeric/boolean attribute types on load.

## Study area and landmarks

`config.STUDY_AREAS["mintal"]` fixes the area as an 11.1 × 6.9 km box from Lipadas
River (west, about 335 m) through the UP Mindanao campus (about 150–235 m) and central
Mintal (about 100–130 m) to the Bago Aplaya coast (south-east, about 10 m).

`data/processed/landmarks.json` records 26 landmarks the team placed in Google Earth
(exported to KML on 2026-12-06): 11 on the UP Mindanao campus, 13 around Mintal, Lipadas
River and Coastal Road Bago Aplaya. A 27th, `hill_avoid_start` ("Road point south of Rehab
Center"), is a road node picked by a route search for Phase 5: from there to Rehab Center
the `high` setting takes a mostly different road (see `hill_avoid_demo`). Each keeps its Google Earth elevation
(`google_earth_elevation_m`) as a cross-check only: the DEM agrees within 13 m at every
landmark (mean +2.5 m). Routing uses DEM elevations.

Every landmark snaps within 98 m of a road. Including `trunk` roads matters here: without
them, Coastal Road Bago Aplaya snapped 219 m inland (the coastal path near it was not
connected to the rest of the network and was dropped), and Dunkin Donuts sat beside
Davao-Bukidnon Road with only a long detour to reach it.

Four named pairs were chosen from the rebuilt graph:

| Pair | Route | Distance | Climb | Rating |
|---|---|---|---|---|
| `hilly_demo` | Dunkin Donuts → Sports Complex | 4.9 km | 156 m | 2.8 Moderate (baseline 1.9) |
| `flat_test` | Minute Burger → UPub | 0.9 km | 8 m (max grade 1.2%) | 1.1 Easy |
| `coast_to_hills` | Coastal Road Bago Aplaya → Lipadas River | 13.3 km | 381 m | 4.2 Very Hard (reverse: 59 m, 3.7 Hard) |
| `hill_avoid_demo` | Road point south of Rehab Center → Rehab Center | 6.05 km (6.11 km with `high`) | 149 m (128 m with `high`) | 3.2 Hard (2.9 Moderate with `high`) |

The optional `flat_area` bbox was removed: the earlier candidate did not meet its own
grade limit, and `flat_test` is the verified flat case. `flat_area_report()` returns
`None` when no `flat_area` is recorded.

Each landmark stores `node_ids` for the `running` (walk) graph from one OSM snapshot. Because node IDs can drift when the graph is
re-downloaded, `src.landmarks` resolves coordinates with
`graph_builder.nearest_node()` against the graph actually loaded, warns when the
result differs from the snapshot, and can validate the whole set:

```python
from src import data_loader
from src.landmarks import validate_landmarks, route_pair

G = data_loader.load_processed("mintal", "running")
report = validate_landmarks(G, "mintal", "running")  # raises on failure
start, goal = route_pair("hilly_demo", G, "mintal", "running")
```

Node IDs are refreshed from the cached raw graphs with
`python -m src.landmarks --refresh`; add `--refresh-download` to force fresh OSM
downloads first. The refresh records the raw-cache download dates and queries in
`node_id_source`, then marks the snapshot current.


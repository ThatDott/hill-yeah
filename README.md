# Hill Yeah!

An elevation-aware route planner for runners in Davao City.
CMSC 170 final project by Justin Dominic S. Veloso and Errol James B. Minguez.

- **Search (core technique):** custom A* over an OpenStreetMap road graph, with edge cost
  `C(u,v) = d(u,v) · (1 + w · p(u,v))`, where `p` penalizes uphill grade.
- **Expert system:** forward-chaining rules that rate the found route 1.0–5.0
  (Easy / Moderate / Hard / Very Hard) and explain the rating.
- **Baselines:** shortest-distance route (NetworkX Dijkstra) for route quality;
  NetworkX Dijkstra and our own uniform-cost search on the elevation-aware cost for
  optimality and efficiency; distance-only rating for the expert system.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python app.py                                      # CLI route planner (toy network)
python app.py --area mintal                        # CLI on the processed Mintal graph
python checkpoint_demo.py                          # toy network, no internet needed
python -m pytest -q                                # unit tests
python -m src.data_loader mintal running --raw-only          # cache raw OSM graph (no DEM)
python -m src.data_loader mintal running --raw-only --refresh # force a fresh OSM download
python -m src.dem                                  # download and convert the DEM tile
python -m src.data_loader mintal running           # processed graph (needs DEM file, see below)
python -m src.landmarks --refresh                  # snap landmark IDs to cached raw graphs
python -m src.landmarks                            # inspect the landmark snapshot
python checkpoint_demo.py mintal
python phase3_demo.py                              # expert-system ratings (toy network)
python phase3_demo.py mintal                       # same, on the processed Mintal graph
python -m src.evaluation optimality                # A* vs UCS vs Dijkstra, all penalties
```

The optimality validation writes `results/optimality_validation.csv` and
`results/optimality_summary.json`; see [docs/VALIDATION.md](docs/VALIDATION.md) for the
method and results.

## Data

| Data | Source | Where |
|---|---|---|
| Raw road network | OpenStreetMap via OSMnx; query and download date in the JSON sidecar | `data/raw/mintal_running_raw.graphml` and `data/raw/mintal_running_raw.json` |
| Processed road network | Raw graph plus DEM elevations and edge grades | `data/processed/<area>_<activity>.graphml` |
| Elevation | Mapzen Terrain Tiles / Tilezen Skadi tile N07E125, SRTM-derived 1 arc-second grid; provenance and download date in the JSON sidecar | `data/raw/dem_N07E125.tif` (not committed) |
| Toy network | hand-built, fictional roads near Mintal | `data/toy/toy_mintal.json` |
| Landmarks | OSM-derived place listings + nearest-node snapshot | `data/processed/landmarks.json` |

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
`osmnx.graph_from_point` with `center=(7.0900, 125.5010)`, `dist=1500`,
`dist_type="bbox"`, `network_type="walk"`, `simplify=True`, and the running
highway filter from `config.CUSTOM_FILTERS` (footpaths, paths, pedestrian and
residential roads, local connectors, and major roads with walkable ways). The
equivalent boundary is `(125.487423, 7.076526, 125.514577, 7.103474)`.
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

`config.STUDY_AREAS["mintal"]` fixes the area as a 1500 m radius around
(7.0900, 125.5010); its `bbox` is the equivalent `(west, south, east, north)` box.
`data/processed/landmarks.json` records 11 named landmarks (name, lat, lon) and two
named pairs: `hilly_demo` and `flat_test`. The flat pair
(`gabbys_garden` → `mintal_public_market`) is a candidate lowland section whose grades
can now be checked numerically on the processed graph with
`src.landmarks.flat_area_report()`.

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

## Reproducing the evaluation

TODO (after Nov 18): `python -m src.evaluation`, with the fixed seed in `config.py`.

## Project layout

```
config.py              settings (study areas, bbox, seed, DEM path)
data/processed/landmarks.json  study area, landmarks, node-ID snapshot, test pairs
checkpoint_demo.py     progress demo: baseline + A* on a small case
app.py                 command-line app: pick landmarks + hill setting, get a rated route
src/geo.py             haversine distance
src/data_loader.py     raw OSM cache, DEM elevations, toy graph loader
src/preprocessing.py   missing elevations, rise and grade per edge
src/graph_builder.py   graph contract and helpers
src/cost_function.py   elevation-aware edge cost            (ours)
src/astar.py           custom A*                            (ours)
src/baseline.py        Dijkstra (NetworkX), UCS (ours) and distance-only baselines
src/route_analyzer.py  route features for the expert system (ours)
src/knowledge_base.py  difficulty rules and thresholds      (ours)
src/inference_engine.py forward chaining                    (ours)
src/difficulty_scorer.py score, category, explanation       (ours)
src/route_service.py   one-call service: landmarks -> both routes -> features -> ratings
src/landmarks.py       landmark loader, node resolution, validation, refresh CLI
src/evaluation.py      experiments
tests/                 pytest unit tests
docs/                  contribution log, AI-use statement
```

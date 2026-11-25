# Hill Yeah!

An elevation-aware route planner for runners and cyclists in Davao City.
CMSC 170 final project by Justin Dominic S. Veloso and Errol James B. Minguez.

- **Search (core technique):** custom A* over an OpenStreetMap road graph, with edge cost
  `C(u,v) = d(u,v) · (1 + w · p(u,v))`, where `p` penalizes uphill grade.
- **Expert system:** forward-chaining rules that rate the found route 1.0–5.0
  (Easy / Moderate / Hard / Very Hard) and explain the rating.
- **Baselines:** shortest-distance route (NetworkX Dijkstra) for route quality;
  uniform-cost search (our A* with h = 0) for efficiency; distance-only rating for the expert system.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python checkpoint_demo.py                          # toy network, no internet needed
python -m pytest -q                                # unit tests
python -m src.data_loader mintal running --raw-only          # cache raw OSM graph (no DEM)
python -m src.data_loader mintal running --raw-only --refresh # force a fresh OSM download
python -m src.data_loader mintal running           # processed graph (needs DEM file, see below)
python -m src.landmarks --refresh                  # snap landmark IDs to cached raw graphs
python -m src.landmarks                            # inspect the landmark snapshot
python checkpoint_demo.py mintal
```

## Data

| Data | Source | Where |
|---|---|---|
| Raw road network | OpenStreetMap via OSMnx; query and download date in the JSON sidecar | `data/raw/mintal_running_raw.graphml` and `data/raw/mintal_running_raw.json` |
| Processed road network | Raw graph plus DEM elevations and edge grades | `data/processed/<area>_<activity>.graphml` |
| Elevation | TODO: SRTM 1 arc-second (or Copernicus GLO-30) tile N07E125, with link and download date | `data/raw/dem_N07E125.tif` (not committed) |
| Toy network | hand-built, fictional roads near Mintal | `data/toy/toy_mintal.json` |
| Landmarks | OSM-derived place listings + nearest-node snapshot | `data/processed/landmarks.json` |

## Raw OSM cache

`python -m src.data_loader mintal running --raw-only` calls
`osmnx.graph_from_point` with `center=(7.0900, 125.5010)`, `dist=1500`,
`dist_type="bbox"`, `network_type="walk"`, `simplify=True`, and the running
highway filter from `config.CUSTOM_FILTERS` (footpaths, paths, pedestrian and
residential roads, local connectors, and major roads with walkable ways). The
equivalent boundary is `(125.487423, 7.076526, 125.514577, 7.103474)`.
Cycling uses `network_type="bike"` with no custom filter.

The GraphML file is the raw cache; the JSON sidecar records the exact query,
UTC download date, study-area boundary, node/edge counts, and validation report.
`data_loader.load_raw_network("mintal", "running")` reloads it offline. The cache
is reused unless the stored schema/query differs from `config.py`; `--refresh`
forces a new download. Validation fails on an empty graph or any landmark more
than `config.LANDMARK_SNAP_MAX_M` from its nearest node, and reports reachability
of the named route pairs.

## Study area and landmarks

`config.STUDY_AREAS["mintal"]` fixes the area as a 1500 m radius around
(7.0900, 125.5010); its `bbox` is the equivalent `(west, south, east, north)` box.
`data/processed/landmarks.json` records 11 named landmarks (name, lat, lon) and two
named pairs: `hilly_demo` and `flat_test`. The flat pair
(`gabbys_garden` → `mintal_public_market`) is a candidate lowland section; the DEM
from issue #4 is needed to verify its grades numerically.

Each landmark stores `node_ids` per activity (`running` = walk graph, `cycling` =
bike graph) from one OSM snapshot. Because node IDs can drift when the graph is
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
app.py                 user interface (built last)
src/geo.py             haversine distance
src/data_loader.py     raw OSM cache, DEM elevations, toy graph loader
src/preprocessing.py   missing elevations, rise and grade per edge
src/graph_builder.py   graph contract and helpers
src/cost_function.py   elevation-aware edge cost            (ours)
src/astar.py           custom A*                            (ours)
src/baseline.py        NetworkX Dijkstra baselines
src/route_analyzer.py  route features for the expert system (ours)
src/knowledge_base.py  difficulty rules and thresholds      (ours)
src/inference_engine.py forward chaining                    (ours)
src/difficulty_scorer.py score, category, explanation       (ours)
src/route_service.py   integration
src/landmarks.py       landmark loader, node resolution, validation, refresh CLI
src/evaluation.py      experiments
tests/                 pytest unit tests
docs/                  contribution log, AI-use statement
```

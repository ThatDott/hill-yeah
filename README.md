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
python checkpoint_demo.py            # toy network, no internet needed
python -m pytest -q                  # unit tests
python -m src.data_loader mintal running   # build the real Mintal graph (needs DEM file, see below)
python -m src.landmarks                    # inspect the landmark snapshot
python checkpoint_demo.py mintal
```

## Data

| Data | Source | Where |
|---|---|---|
| Road network | OpenStreetMap via OSMnx | downloaded by `src/data_loader.py` |
| Elevation | TODO: SRTM 1 arc-second (or Copernicus GLO-30) tile N07E125, with link and download date | `data/raw/dem_N07E125.tif` (not committed) |
| Toy network | hand-built, fictional roads near Mintal | `data/toy/toy_mintal.json` |
| Landmarks | OSM-derived place listings + nearest-node snapshot | `data/processed/landmarks.json` |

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

The node-ID snapshot is still pending: the Overpass endpoints were unreachable
when the file was created. Once OSM access is available, run
`python -m src.landmarks --refresh` to download both networks, fill in the IDs,
and mark the snapshot current.

## Reproducing the evaluation

TODO (after Nov 18): `python -m src.evaluation`, with the fixed seed in `config.py`.

## Project layout

```
config.py              settings (study areas, bbox, seed, DEM path)
data/processed/landmarks.json  study area, landmarks, node-ID snapshot, test pairs
checkpoint_demo.py     progress demo: baseline + A* on a small case
app.py                 user interface (built last)
src/geo.py             haversine distance
src/data_loader.py     OSM download, DEM elevations, toy graph loader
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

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
python checkpoint_demo.py mintal
```

## Data

| Data | Source | Where |
|---|---|---|
| Road network | OpenStreetMap via OSMnx | downloaded by `src/data_loader.py` |
| Elevation | TODO: SRTM 1 arc-second (or Copernicus GLO-30) tile N07E125, with link and download date | `data/raw/dem_N07E125.tif` (not committed) |
| Toy network | hand-built, fictional roads near Mintal | `data/toy/toy_mintal.json` |

## Reproducing the evaluation

TODO (after Nov 18): `python -m src.evaluation`, with the fixed seed in `config.py`.

## Project layout

```
config.py              settings (study areas, seed, DEM path)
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
src/evaluation.py      experiments
tests/                 pytest unit tests
docs/                  contribution log, AI-use statement
```

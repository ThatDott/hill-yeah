# Hill Yeah!

A route planner for runners in Davao City that knows about hills.
Pick a start and a destination, choose how much you want to avoid climbs, and get a
route with a difficulty rating and an explanation.

CMSC 170 final project by Justin Dominic S. Veloso and Errol James B. Minguez.

## How it works

1. **Map data:** an OpenStreetMap walking network around Mintal, with elevations from a
   30 m digital elevation model (DEM).
2. **Search:** our own A* finds the cheapest route, where uphill edges cost extra:
   `cost = distance × (1 + w × uphill grade)`.
   The hill setting `w` is `distance_only` (0), `low` (1), or `high` (5).
3. **Rating:** a forward-chaining expert system scores the route from 1.0 to 5.0
   (Easy, Moderate, Hard, Very Hard) and explains why.

We compare against a shortest-distance route, NetworkX Dijkstra, and our own
uniform-cost search to check route quality and that A* is optimal.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Quick start

The toy network works offline with no downloads:

```bash
python app.py                    # interactive route planner
python app.py --hill high        # avoid hills strongly
python -m pytest -q              # run the tests
```

Run `python app.py --help` for all options (`--start`, `--dest`, `--hill`, `--full-path`).

## Using the real Mintal map

Build the data once (needs internet):

```bash
python -m src.data_loader mintal running --raw-only   # download the OSM road network
python -m src.dem                                     # download the elevation tile
python -m src.data_loader mintal running              # add elevations and grades
```

Then:

```bash
python app.py --area mintal
```

## Other commands

| Command | What it does |
|---|---|
| `python checkpoint_demo.py [mintal]` | Baseline vs A* on a small case |
| `python phase3_demo.py [mintal]` | Expert-system ratings demo |
| `python -m src.evaluation optimality` | A* vs UCS vs Dijkstra; writes to `results/` |
| `python -m src.landmarks [--refresh]` | Inspect or refresh landmark node IDs |

## Project layout

```
app.py          command-line app
config.py       settings (study area, hill weights, thresholds)
src/            routing, data loading, expert system, evaluation
data/           toy network, landmarks, cached map data
tests/          unit tests
docs/           detailed documentation
```

Key modules: `astar.py` (A*), `cost_function.py` (edge cost), `baseline.py`
(Dijkstra/UCS), `knowledge_base.py` + `inference_engine.py` + `difficulty_scorer.py`
(expert system), `route_service.py` (ties it all together).

## More documentation

- [docs/DATA.md](docs/DATA.md): data sources, schemas, DEM processing, landmarks
- [docs/VALIDATION.md](docs/VALIDATION.md): optimality validation method and results
- [docs/KNOWLEDGE_BASE.md](docs/KNOWLEDGE_BASE.md): difficulty rules
- [docs/AI_USE.md](docs/AI_USE.md), [docs/CONTRIBUTION_LOG.md](docs/CONTRIBUTION_LOG.md)

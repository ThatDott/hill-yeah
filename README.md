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
python app.py --map --open       # also save an HTML map and view it on localhost
python -m pytest -q              # run the tests
```

Run `python app.py --help` for all options (`--start`, `--dest`, `--hill`, `--full-path`,
`--map`, `--open`). For maps, see [Route maps](#route-maps).

## Demo network (mock data)

Real Mintal is too gentle to show the hill setting or the harder ratings, so `--area demo`
loads a mock network (`data/demo/demo_network.json`, fictional roads built by
`python -m src.demo_network`). From Campus Gate, four destinations sit at 2 km, 5K, 10K and
half-marathon distance, each reachable by a steep, a rolling or a flat route. Each hill
setting picks a different one:

| Destination | `distance_only` (steep) | `low` (rolling) | `high` (flat) |
|---|---|---|---|
| Campus Loop Point (2 km) | 2.00 km, 120 m: 2.4 Moderate | 2.05 km, 40 m: 1.6 Easy | 2.20 km, 2 m: 1.4 Easy |
| 5K Turnaround | 5.00 km, 150 m: 3.0 Hard | 5.05 km, 60 m: 2.2 Moderate | 5.30 km, 5 m: 2.0 Moderate |
| 10K Turnaround | 10.0 km, 250 m: 4.2 Very Hard | 10.1 km, 80 m: 3.7 Hard | 10.4 km, 5 m: 3.0 Hard |
| Half Marathon Point | 21.1 km, 500 m: 5.0 Very Hard | 21.25 km, 120 m: 4.7 Very Hard | 21.7 km, 10 m: 4.0 Very Hard |

```bash
python app.py --area demo --start demo_campus_gate --dest demo_5k_turnaround --hill distance_only
python app.py --area demo --start demo_campus_gate --dest demo_5k_turnaround --hill low
python app.py --area demo --start demo_campus_gate --dest demo_5k_turnaround --hill high
```

## Using the real Mintal map

The processed Mintal graph is included in `data/processed/`, so this works straight away:

```bash
python app.py --area mintal
```

To rebuild the data from scratch (needs internet):

```bash
python -m src.data_loader mintal running --raw-only   # download the OSM road network
python -m src.dem                                     # download the elevation tile
python -m src.data_loader mintal running              # add elevations and grades
```

## Route maps

Each route can be saved as an interactive map. It shows:

- start and destination markers
- the elevation-aware route (solid blue) and the shortest-distance route (dashed grey)
- steep segments (red)
- a summary panel comparing both routes

### 1. Plan a route and open its map

```bash
python app.py --area mintal --start mintal_public_market \
              --dest mintal_elementary_school --hill high --open
```

This prints the route as usual, saves the map to
`outputs/maps/<start>_to_<dest>_<hill>.html`, and opens it in your browser. The terminal
keeps running while you look at the map. Press **Ctrl-C** to stop it.

- Without `--start`, `--dest` or `--hill`, the app asks for each one (a numbered landmark
  menu).
- Without `--area mintal`, the app uses the offline toy network.
- Use `--map` instead of `--open` to save the map without opening it. Use
  `--map path/to/file.html` to save it somewhere else.

### 2. View a saved map later

```bash
python -m src.map_visualizer serve outputs/maps/<file>.html   # one map
python -m src.map_visualizer serve                            # pick from all saved maps
```

| Option | Effect |
|---|---|
| `--port 8000` | Use a fixed port instead of any free one |
| `--no-browser` | Don't open a browser; open the printed `http://127.0.0.1:...` link yourself |

### 3. Run the visualizer from Python

The map builder is `src/map_visualizer.py`. It takes the result of the route service, so
you can make maps from a script or notebook:

```python
from src import data_loader, landmarks
from src import map_visualizer as mv
from src.route_service import RouteRequest, run_route_service

G = data_loader.load_processed("mintal", "running")
data = landmarks.load_landmarks()
result = run_route_service(
    G, RouteRequest("mintal_public_market", "mintal_elementary_school", "high"), data
)
names = {lm["id"]: lm["name"] for lm in landmarks.landmarks_for("mintal", data)}

m = mv.build_map(G, result, names)              # folium.Map with both routes
path = mv.save_map(m, mv.default_map_path(result))
mv.serve_map(path)                              # open in the browser; Ctrl-C to stop
```

| Function | What it does |
|---|---|
| `build_map(G, result, names=None)` | Builds the map. `names` maps landmark ids to display names; ids are shown without it |
| `default_map_path(result)` | Returns `outputs/maps/<start>_to_<dest>_<hill>.html` |
| `save_map(m, path)` | Saves the map as one HTML file, creating folders as needed |
| `serve_map(path=None, port=0, open_browser=True)` | Serves a map (or the maps folder) on `127.0.0.1` until Ctrl-C |

Run the visualizer's tests with `python -m pytest -q tests/test_map_visualizer.py`.

### Why not just double-click the HTML file?

The background map comes from OpenStreetMap. Their
[tile usage policy](https://operations.osmfoundation.org/policies/tiles/) requires the
browser to send a `Referer` header, and browsers don't send one for files opened from disk.
So the map has to be served over `http://` by the commands above. Opened as a file, it
shows the routes on a blank background with a note on how to serve it.

### Troubleshooting

| Problem | Fix |
|---|---|
| The browser doesn't open | Copy the `http://127.0.0.1:...` link from the terminal into your browser |
| Grey background with a yellow note | The file was opened directly. Use `python -m src.map_visualizer serve` |
| "Address already in use" | Leave `--port` off, or pick another port |
| No map tiles at all | Check your internet connection; the map and its tiles load online |

Maps are saved in `outputs/maps/`, which is git-ignored.

## Other commands

| Command | What it does |
|---|---|
| `python checkpoint_demo.py [mintal]` | Baseline vs A* on a small case |
| `python phase3_demo.py [mintal]` | Expert-system ratings demo |
| `python -m src.evaluation optimality` | A* vs UCS vs Dijkstra; writes to `results/` |
| `python -m src.landmarks [--refresh]` | Inspect or refresh landmark node IDs |
| `python -m src.map_visualizer serve [file]` | View saved route maps in the browser |

## Project layout

```
app.py          command-line app
config.py       settings (study area, hill weights, thresholds)
src/            routing, data loading, expert system, evaluation
data/           toy and demo networks, landmarks, cached map data
tests/          unit tests
docs/           detailed documentation
```

Key modules: `astar.py` (A*), `cost_function.py` (edge cost), `baseline.py`
(Dijkstra/UCS), `knowledge_base.py` + `inference_engine.py` + `difficulty_scorer.py`
(expert system), `route_service.py` (ties it all together), `map_visualizer.py`
(Folium route map).

## More documentation

- [docs/DATA.md](docs/DATA.md): data sources, schemas, DEM processing, landmarks
- [docs/VALIDATION.md](docs/VALIDATION.md): optimality validation method and results
- [docs/KNOWLEDGE_BASE.md](docs/KNOWLEDGE_BASE.md): difficulty rules
- [docs/AI_USE.md](docs/AI_USE.md), [docs/CONTRIBUTION_LOG.md](docs/CONTRIBUTION_LOG.md)

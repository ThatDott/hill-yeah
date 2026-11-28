# Phase 4 — Integration (`src/route_service.py`, #16)

One call answers a route request end to end:

```python
from src import data_loader
from src.route_service import RouteRequest, run_route_service

G = data_loader.load_processed("mintal", "running")
result = run_route_service(
    G, RouteRequest("mintal_public_market", "mintal_national_high_school", "high")
)
result.elevation_aware.expert.explanation   # why the A* route got its rating
result.as_dict()                            # JSON-friendly, for the UI or saved results
```

## Input: `RouteRequest`

| field | meaning |
|---|---|
| `start`, `destination` | landmark ids from `data/processed/landmarks.json` |
| `hill_setting` | a key of `config.HILL_WEIGHTS` (`distance_only`, `low`, `high`) or any finite `w >= 0` |
| `activity` | `"running"`, the only one in `config.NETWORK_TYPE` |

Landmarks are snapped to the nearest graph node at request time. A landmark more than
`config.LANDMARK_SNAP_MAX_M` from the network is rejected.

## Output: `RouteResult`

- `w`, `start_node`, `goal_node`, plus the original `request`
- `elevation_aware`: custom A* with `make_cost_fn(w)` and `straight_line_heuristic`
- `shortest_distance`: Dijkstra on length (`baseline.shortest_distance_route`)

Each route is a `RatedRoute` with `path`, `cost`, `expanded`, `runtime_s`, the four
`features`, the `expert` rating (`difficulty_scorer.rate`) and the `baseline` rating
(`baseline_rating.distance_only_rating`).

## Errors

All errors subclass `RouteServiceError`:

- `InvalidRequestError` (also a `ValueError`): unknown landmark, hill setting or activity,
  a negative or non-finite `w`, or a landmark off the network.
- `NoRouteError`: no path from the start to the destination.

A start that equals the destination is valid. It gives a zero-length route rated Easy.

## Lower-level helpers

`plan_route(G, start_node, goal_node, activity, w)` and
`shortest_route(G, start_node, goal_node, activity)` work on graph nodes directly and
return one `RatedRoute` each.

## Tests

```bash
python -m pytest -q tests/test_route_service.py
```

The tests run on the toy network, using the `toy_landmarks` fixture in `tests/conftest.py`
(one landmark on every toy node). Node `X` covers the unreachable case.

# CLI (`app.py`, #17)

```bash
python app.py                         # interactive, toy network (no internet needed)
python app.py --area mintal           # interactive, processed Mintal graph
python app.py --area mintal --start mintal_public_market \
              --dest mintal_national_high_school --hill high --full-path
```

Any of `--start`, `--dest` or `--hill` that is left out is asked for at a prompt. A
landmark can be picked by its number or its id, and a hill setting by its number (1–3) or
its name. Invalid answers are re-prompted, and the destination must differ from the start.
On the toy network, each node is a landmark named `lm_<node>` (from
`landmarks.toy_landmarks`).

The output shows the elevation-aware route (long Mintal paths are shortened unless you
pass `--full-path`), the four features, the expert score, category, fired rules and
explanation, and the distance-only baseline (with a note when it disagrees). It ends with
a one-line comparison against the shortest-distance route.

| exit code | meaning |
|---|---|
| 0 | route shown |
| 1 | no route, input ended at a prompt, the Mintal graph is not built (the message gives the build command), or the map could not be saved |
| 2 | invalid `--start` or `--dest` (the valid ids are listed), or another request error |

Tests: `python -m pytest -q tests/test_app.py`. They drive `main(argv, input_fn, out)`
with scripted answers on the toy network.

# Route map (`src/map_visualizer.py`, #18)

```bash
python app.py --start lm_S --dest lm_G --hill high --map        # outputs/maps/lm_S_to_lm_G_high.html
python app.py --area mintal --start mintal_public_market \
              --dest mintal_national_high_school --hill high --map --open
python app.py ... --map path/to/route.html                       # custom location
python -m src.map_visualizer serve outputs/maps/<file>.html      # view a saved map
python -m src.map_visualizer serve                               # browse all saved maps
```

**View maps through the local server, not by double-clicking the file.** The background
tiles come from `tile.openstreetmap.org`, and the
[OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/) requires
browsers to send a valid `Referer`. Browsers send none for `file://` pages, so OSM blocks
those tiles ("Access blocked"). `--open` and `serve` start a server on `127.0.0.1` (any free
port, `--port` to pick one) and open the map over `http://`; press Ctrl-C to stop it.
Opened as a file, the map draws the routes on a blank background and shows a note with the
`serve` command, and it makes no tile requests.

How the map follows the tile policy (settings in `config.py`, next to `OSM_TILE_URL`):

| policy rule | what the map does |
|---|---|
| use `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, no `a/b/c` subdomains | `config.OSM_TILE_URL`, max zoom 19 |
| browsers must send a valid Referer and not suppress it | served over localhost; `<meta name="referrer" content="strict-origin-when-cross-origin">`; no tile requests from `file://` |
| clear attribution, bottom right, not hidden by UI | "© OpenStreetMap contributors" linking to /copyright, plus a "Report a map issue" link; layer control moved to the bottom left |
| no bulk download, prefetch, offline use or headless bots | only the viewer's browser fetches tiles, for the area on screen; nothing in Python downloads tiles, and tests check the HTML only |
| honour caching headers | left to the browser's normal HTTP cache |

```python
from src import map_visualizer as mv
m = mv.build_map(G, result, names)          # result: RouteResult; names: {landmark id: name}
mv.save_map(m, mv.default_map_path(result))
```

The map is one standalone HTML file with:

- **start** (green) and **destination** (red) markers, labelled with the landmark name
- the **elevation-aware route** (solid blue) and the **shortest-distance route** (dashed grey)
  in separate layers you can toggle (layer control at the bottom right)
- a **steep segments** overlay (red) on elevation-aware edges with grade >= `config.STEEP_GRADE`
- a **popup on each route** with distance, elevation gain, max sustained grade, steep share,
  expert rating, distance-only baseline and node count
- a **summary panel** (top right) comparing both routes side by side, with the expert
  explanation under "Why this rating"

Each hop is drawn with the parallel edge the router chose (the A* cost function for the
elevation-aware route, length for the shortest route), the same choice `route_analyzer`
makes, so the line matches the reported features. Edges with an OSMnx `geometry` follow
the road shape; others are straight node-to-node segments. A start equal to the destination
gives markers only.

`--open` implies `--map` and keeps the CLI running until Ctrl-C. If the file cannot be written the CLI prints why and exits with 1.
`outputs/` is git-ignored. Viewing the map needs internet: Leaflet loads from a CDN and the
tiles from OpenStreetMap.

Tests: `python -m pytest -q tests/test_map_visualizer.py tests/test_app.py`.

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
| 1 | no route, input ended at a prompt, or the Mintal graph is not built (the message gives the build command) |
| 2 | invalid `--start` or `--dest` (the valid ids are listed), or another request error |

Tests: `python -m pytest -q tests/test_app.py`. They drive `main(argv, input_fn, out)`
with scripted answers on the toy network.

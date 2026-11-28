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

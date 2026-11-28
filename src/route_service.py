"""One service call: landmark request -> routes -> features -> expert + baseline ratings.

    result = run_route_service(G, RouteRequest("mintal_public_market",
                                               "mintal_national_high_school", "high"))

For the requested hill setting it builds two routes between the snapped landmark nodes:
  * elevation_aware   - custom A* on C = length * (1 + w * max(grade, 0))
  * shortest_distance - Dijkstra on length only
Each route is analysed into the four features, rated by the expert system (`rate`) and
by the distance-only baseline, and returned in one RouteResult.

Bad input raises InvalidRequestError; a destination with no path raises NoRouteError.
Both subclass RouteServiceError so a UI can catch them in one place.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import config
from src import landmarks
from src.astar import SearchResult, astar, straight_line_heuristic
from src.baseline import shortest_distance_route
from src.baseline_rating import distance_only_rating
from src.cost_function import make_cost_fn
from src.difficulty_scorer import DifficultyResult, rate
from src.geo import haversine_m
from src.graph_builder import nearest_node
from src.route_analyzer import RouteFeatures, analyze_route


class RouteServiceError(Exception):
    """Base class for every error the route service raises on purpose."""


class InvalidRequestError(RouteServiceError, ValueError):
    """The request itself is wrong: unknown landmark, hill setting or activity."""


class NoRouteError(RouteServiceError):
    """The destination cannot be reached from the start on this network."""


@dataclass(frozen=True)
class RouteRequest:
    start: str                          # landmark id
    destination: str                    # landmark id
    hill_setting: str | float = "low"   # key of config.HILL_WEIGHTS, or w >= 0
    activity: str = "running"


@dataclass
class RatedRoute:
    label: str                  # "elevation_aware" or "shortest_distance"
    path: list
    cost: float                 # weighted cost (A*) or metres (shortest distance)
    expanded: int
    runtime_s: float
    features: RouteFeatures
    expert: DifficultyResult
    baseline: DifficultyResult


@dataclass
class RouteResult:
    request: RouteRequest
    w: float
    start_node: object
    goal_node: object
    elevation_aware: RatedRoute
    shortest_distance: RatedRoute

    def as_dict(self) -> dict:
        """Plain, JSON-serialisable view of the whole result."""
        return asdict(self)


def resolve_hill_weight(setting) -> float:
    """Turn a hill-setting name or a number into a validated weight w."""
    if isinstance(setting, str):
        if setting not in config.HILL_WEIGHTS:
            names = ", ".join(config.HILL_WEIGHTS)
            raise InvalidRequestError(f"unknown hill setting {setting!r}; use one of {names}")
        return float(config.HILL_WEIGHTS[setting])
    if isinstance(setting, bool) or not isinstance(setting, (int, float)):
        raise InvalidRequestError(f"hill setting must be a name or a number, got {setting!r}")
    if not math.isfinite(setting) or setting < 0:
        raise InvalidRequestError(f"hill weight must be finite and >= 0, got {setting!r}")
    return float(setting)


def resolve_endpoint(G, landmark_id, landmarks_data=None):
    """Snap a landmark to its nearest graph node, rejecting landmarks off the network."""
    try:
        lm = landmarks.get_landmark(landmark_id, landmarks_data)
    except KeyError:
        raise InvalidRequestError(f"unknown landmark {landmark_id!r}") from None
    node = nearest_node(G, lm["lat"], lm["lon"])
    snap_m = haversine_m(lm["lat"], lm["lon"], G.nodes[node]["y"], G.nodes[node]["x"])
    if snap_m > config.LANDMARK_SNAP_MAX_M:
        raise InvalidRequestError(
            f"landmark {landmark_id!r} is {snap_m:.0f} m from the nearest road "
            f"(limit {config.LANDMARK_SNAP_MAX_M} m)"
        )
    return node


def _rated(G, label, search: SearchResult, activity, cost_fn) -> RatedRoute:
    features = analyze_route(G, search.path, activity, cost_fn)
    return RatedRoute(
        label=label,
        path=list(search.path),
        cost=search.cost,
        expanded=search.expanded,
        runtime_s=search.runtime_s,
        features=features,
        expert=rate(features),
        baseline=distance_only_rating(features),
    )


def _require_path(search: SearchResult, start, goal):
    if search.path is None:
        raise NoRouteError(f"no route from {start!r} to {goal!r} on this network")


def plan_route(G, start, goal, activity: str, w: float) -> RatedRoute:
    """Elevation-aware A* route between two graph nodes, analysed and rated."""
    cost_fn = make_cost_fn(w)
    search = astar(G, start, goal, cost_fn, straight_line_heuristic)
    _require_path(search, start, goal)
    # Same cost_fn so the analyzer follows the parallel edges A* actually chose.
    return _rated(G, "elevation_aware", search, activity, cost_fn)


def shortest_route(G, start, goal, activity: str) -> RatedRoute:
    """Shortest-distance route between two graph nodes, analysed and rated."""
    search = shortest_distance_route(G, start, goal)
    _require_path(search, start, goal)
    return _rated(G, "shortest_distance", search, activity, None)


def run_route_service(G, request: RouteRequest, landmarks_data=None) -> RouteResult:
    """Answer one route request with both routes, their features and both ratings."""
    if request.activity not in config.NETWORK_TYPE:
        supported = ", ".join(config.NETWORK_TYPE)
        raise InvalidRequestError(
            f"unsupported activity {request.activity!r}; supported: {supported}"
        )
    w = resolve_hill_weight(request.hill_setting)
    start = resolve_endpoint(G, request.start, landmarks_data)
    goal = resolve_endpoint(G, request.destination, landmarks_data)

    try:
        elevation_aware = plan_route(G, start, goal, request.activity, w)
        shortest = shortest_route(G, start, goal, request.activity)
    except NoRouteError:
        raise NoRouteError(
            f"no route from {request.start!r} to {request.destination!r} on this network"
        ) from None

    return RouteResult(
        request=request,
        w=w,
        start_node=start,
        goal_node=goal,
        elevation_aware=elevation_aware,
        shortest_distance=shortest,
    )

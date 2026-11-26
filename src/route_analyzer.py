"""Turn a route (node path) into the features the expert system reasons over.   [Shared]

RouteFeatures is THE interface between routing and the expert system. The same
analyzer is used for elevation-aware and shortest-distance routes, so both are
described on equal terms.

Feature definitions (thresholds in config.py, rationale in docs/KNOWLEDGE_BASE.md):
  distance_km          total horizontal length of the route
  elevation_gain_m     sum of uphill climb, edge by edge
  max_sustained_grade  steepest net climb / SUSTAIN_WINDOW_M over any window of that length;
                       routes shorter than the window use their overall grade; never < 0
  steep_share          fraction (0-1) of route length on edges with grade >= STEEP_GRADE

Climb is measured as length * grade, using the preprocessed (clipped) grade. This is the
same quantity the cost function penalizes, and the clip suppresses DEM noise on short edges.
"""
from bisect import bisect_right
from dataclasses import asdict, dataclass

import config
from src.graph_builder import path_edges

SUSTAIN_WINDOW_M = config.SUSTAIN_WINDOW_M
STEEP_GRADE = config.STEEP_GRADE


@dataclass
class RouteFeatures:
    activity: str               # "running"
    distance_km: float
    elevation_gain_m: float     # sum of positive climb along the route
    max_sustained_grade: float  # steepest average grade over any window of SUSTAIN_WINDOW_M
    steep_share: float          # fraction (0-1) of route length with grade >= STEEP_GRADE

    def as_facts(self) -> dict:
        """Initial working memory for the inference engine."""
        return asdict(self)


def _edge_length(edge) -> float:
    return edge["length"]


def _edge_climb(edge) -> float:
    """Signed elevation change over an edge (negative when downhill)."""
    return edge["length"] * edge["grade"]


def elevation_profile(edges):
    """Return cumulative (distances_m, elevations_m) along the edges, starting at (0, 0)."""
    distances, elevations = [0.0], [0.0]
    for edge in edges:
        distances.append(distances[-1] + _edge_length(edge))
        elevations.append(elevations[-1] + _edge_climb(edge))
    return distances, elevations


def _elevation_at(distances, elevations, x: float) -> float:
    """Linearly interpolate the profile's elevation at distance x along the route."""
    i = bisect_right(distances, x) - 1
    if i >= len(distances) - 1:
        return elevations[-1]
    span = distances[i + 1] - distances[i]
    return elevations[i] + (elevations[i + 1] - elevations[i]) * (x - distances[i]) / span


def max_sustained_grade(distances, elevations, window_m: float = SUSTAIN_WINDOW_M) -> float:
    """Steepest average uphill grade over any window of window_m metres."""
    total = distances[-1]
    if total == 0:
        return 0.0
    if total <= window_m:
        return max((elevations[-1] - elevations[0]) / total, 0.0)

    # The profile is piecewise linear, so the best window starts or ends at a profile point.
    starts = {d for d in distances if d + window_m <= total}
    starts |= {d - window_m for d in distances if d >= window_m}

    def elevation(x):
        return _elevation_at(distances, elevations, x)

    best_climb = max(elevation(a + window_m) - elevation(a) for a in starts)
    return max(best_climb / window_m, 0.0)


def analyze_route(G, path, activity: str = "running", cost_fn=None) -> RouteFeatures:
    """Compute the four route features for `path` on prepared graph G.

    cost_fn selects which parallel edge was used on each hop. Pass the routing cost
    function; it defaults to the shortest edge. A single-node path gives all-zero features.
    Raises ValueError for an empty path or a hop with no edge.
    """
    if not path:
        raise ValueError("path must contain at least one node")

    edges = path_edges(G, path, cost_fn or _edge_length)
    distances, elevations = elevation_profile(edges)
    total_m = distances[-1]

    gain_m = sum(max(_edge_climb(e), 0.0) for e in edges)
    steep_m = sum(_edge_length(e) for e in edges if e["grade"] >= STEEP_GRADE)

    return RouteFeatures(
        activity=activity,
        distance_km=total_m / 1000.0,
        elevation_gain_m=gain_m,
        max_sustained_grade=max_sustained_grade(distances, elevations),
        steep_share=steep_m / total_m if total_m > 0 else 0.0,  # zero-length route: no share
    )

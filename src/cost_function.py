"""Elevation-aware edge cost  C(u,v) = d(u,v) * (1 + w * p(u,v)).          [Member 1 - YOUR CODE]

Penalty: p(u,v) = max(grade, 0), where grade is the DIRECTED rise/length of the edge.

Why this p: d * max(grade, 0) is the number of metres climbed on the edge, so the cost is
"metres travelled + w * metres climbed". The weight w is therefore a linear
climb-to-distance equivalence: how many extra flat metres one metre of climb is worth.
Naismith's rule has the same form (5 km flat ~ 600 m climb, i.e. w of about 8.3). It is
deliberately simple: descents get neither a bonus nor a penalty.

Why it is safe for A*: w >= 0 and p >= 0, so C(u,v) >= d(u,v) on every edge. A
straight-line distance that never exceeds road distance therefore never exceeds cost.

Limitation: "grade" is clipped to +/- config.GRADE_CLIP during preprocessing, so the cost
understates the climb on clipped edges (usually DEM noise on short edges).

Fixed settings live in config.HILL_WEIGHTS; any other finite w >= 0 is also accepted.
"""
import math
from numbers import Real


def _finite_number(value, name: str) -> float:
    """Return value as a float, or raise ValueError if it is not a finite real number."""
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return float(value)


def hill_penalty(grade: float) -> float:
    """p(u,v): the grade itself when uphill, 0 when flat or downhill.

    Raises ValueError for a missing (None), non-numeric, or non-finite grade.
    """
    return max(_finite_number(grade, "grade"), 0.0)


def make_cost_fn(w: float):
    """Return a function edge_attrs -> cost (metres-equivalent) for hill weight w.

    The returned function is passed to both A* and baseline.dijkstra_route, so the two are
    always compared on exactly the same costs. w = 0 gives plain distance.

    Raises ValueError if w is not a finite number >= 0. The returned function raises
    ValueError for an edge without a valid grade, at every w including 0, so routes are
    never computed silently on incomplete elevation data.
    """
    weight = _finite_number(w, "hill weight w")
    if weight < 0:
        raise ValueError(f"hill weight w must be >= 0, got {w!r}")

    def cost(edge_attrs) -> float:
        return edge_attrs["length"] * (1.0 + weight * hill_penalty(edge_attrs.get("grade")))

    return cost

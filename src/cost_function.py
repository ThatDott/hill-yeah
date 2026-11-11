"""Elevation-aware edge cost  C(u,v) = d(u,v) * (1 + w * p(u,v)).          [Member 1 - YOUR CODE]

Rules the implementation must respect (they are what make A* admissible):
  * w >= 0 and p(u,v) >= 0, so C(u,v) >= d(u,v) for every edge.
  * p depends on the DIRECTED grade (edge attr "grade"); downhill must not make an edge
    cheaper than its length.
  * Write down in the report why you chose this p (literature, e.g. Naismith-style
    climb-to-distance equivalences) - this is a graded design choice.
"""


def hill_penalty(grade: float) -> float:
    """p(u,v): non-negative penalty from a directed grade (rise/length).

    TODO(member 1): implement and justify. Start simple (e.g. only uphill counts).
    """
    raise NotImplementedError("hill_penalty: write this yourselves")


def make_cost_fn(w: float):
    """Return a function edge_attrs -> cost (metres-equivalent) for hill weight w.

    The returned function is passed to both your A* and baseline.dijkstra_route, so the
    two are always compared on exactly the same costs.

    TODO(member 1): implement using hill_penalty().
    """
    raise NotImplementedError("make_cost_fn: write this yourselves")

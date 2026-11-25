"""Custom A* search.                                                        [Member 1 - YOUR CODE]

Must NOT call networkx shortest-path functions. Use heapq for the frontier.

Contract (tests/test_astar.py relies on it):
    astar(G, source, target, cost_fn, heuristic) -> SearchResult
      - cost_fn(edge_attrs) -> float           (from cost_function.make_cost_fn)
      - heuristic(G, node, target) -> float    (h = 0 everywhere gives uniform-cost search)
      - G is a MultiDiGraph: when there are parallel edges u->v use the cheapest one
      - source == target  -> path [source], cost 0
      - unreachable       -> path None, cost inf
      - `expanded` counts nodes popped whose outgoing edges were relaxed. Do not count the
        target or dead ends, so the numbers match src/baseline.py (efficiency table)
"""
from dataclasses import dataclass
from typing import Callable, List, Optional


@dataclass
class SearchResult:
    path: Optional[List]      # list of node ids from source to target, or None
    cost: float               # total cost of the path (inf if none)
    expanded: int             # nodes popped and relaxed (not the target or dead ends)
    runtime_s: float = 0.0    # wall-clock time of the search


def zero_heuristic(G, node, target) -> float:
    """h(n) = 0  ->  A* must match uniform-cost search (baseline.ucs_route)."""
    return 0.0


def straight_line_heuristic(G, node, target) -> float:
    """h(n) = straight-line distance to target.

    TODO(member 1): implement with src.geo.node_distance_m and argue admissibility.
    Optional stronger heuristic worth considering: also add a lower bound on the
    unavoidable climbing cost to reach the target - and prove it never overestimates.
    """
    raise NotImplementedError("straight_line_heuristic: write this yourselves")


def astar(G, source, target, cost_fn: Callable, heuristic: Callable = zero_heuristic) -> SearchResult:
    """TODO(member 1): implement A* (priority queue, g(n), f = g + h, parent map, reconstruction)."""
    raise NotImplementedError("astar: write this yourselves")

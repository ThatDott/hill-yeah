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
import heapq
import itertools
import math
import time
from numbers import Real

from src.geo import node_distance_m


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
    """h(n) = straight-line distance to target."""
    return node_distance_m(G, node, target)


def astar(G, source, target, cost_fn: Callable, heuristic: Callable = zero_heuristic) -> SearchResult:
    """Find a minimum-cost route from source to target with custom A*."""
    if not (G.is_directed() and G.is_multigraph()):
        raise ValueError(f"graph must be a directed multigraph, got {type(G).__name__}")
    for name, node in (("source", source), ("target", target)):
        if node not in G:
            raise ValueError(f"{name} node {node!r} is not in the graph")

    if source == target:
        return SearchResult(path=[source], cost=0.0, expanded=0)

    order = itertools.count()
    start = time.perf_counter()
    source_h = _validate_heuristic(heuristic(G, source, target), source)
    frontier = [(source_h, next(order), 0.0, source)]
    g_score = {source: 0.0}
    parent = {source: None}
    closed = set()
    expanded = 0

    while frontier:
        _, _, g, node = heapq.heappop(frontier)
        if g != g_score[node]:
            continue
        g = g_score[node]
        if node in closed:
            continue

        closed.add(node)
        if node == target:
            return SearchResult(
                path=_reconstruct(parent, target),
                cost=g,
                expanded=expanded,
                runtime_s=time.perf_counter() - start,
            )

        neighbours = G.adj[node]
        if neighbours:
            expanded += 1

        for neighbour, edges in neighbours.items():
            cheapest = math.inf
            for edge_attrs in edges.values():
                edge_cost = cost_fn(edge_attrs)
                cheapest = min(cheapest, _validate_edge_cost(edge_cost, node, neighbour))

            if cheapest == math.inf:
                continue

            new_g = g + cheapest
            if neighbour not in g_score or new_g < g_score[neighbour]:
                g_score[neighbour] = new_g
                parent[neighbour] = node
                h = _validate_heuristic(heuristic(G, neighbour, target), neighbour)
                heapq.heappush(
                    frontier,
                    (new_g + h, next(order), new_g, neighbour),
                )

    return SearchResult(
        path=None,
        cost=math.inf,
        expanded=expanded,
        runtime_s=time.perf_counter() - start,
    )


def _validate_edge_cost(value, u, v):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value < 0:
        raise ValueError(
            f"cost of edge {u!r} -> {v!r} must be "
            f"a finite number >= 0, got {value!r}"
        )
    return float(value)


def _validate_heuristic(value, node):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value < 0:
        raise ValueError(
            f"heuristic for node {node!r} must be "
            f"a finite number >= 0, got {value!r}"
        )
    return float(value)


def _reconstruct(parent, target):
    path = [target]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    path.reverse()
    return path

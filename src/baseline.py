"""Routing baselines that the custom A* is compared against.

1. dijkstra_route(cost_fn)  - NetworkX Dijkstra on any edge-cost function (the brief allows
                              libraries for baselines). An independent oracle: with the same
                              cost function, A* must return the same total cost.
2. ucs_route(cost_fn)       - our own uniform-cost search. Does not use NetworkX's search, so
                              it and Dijkstra check each other.
3. shortest_distance_route  - Dijkstra on length only. The route-quality baseline: "what
                              would a normal map app give you?" Its cost is in metres.

All three take a directed multigraph, use the cheapest parallel edge on each hop, stop when
the target is reached, and return a SearchResult (path, cost, expanded, runtime_s).

Expanded nodes: a node is expanded when it is popped and its outgoing edges are relaxed. The
target (the search stops there) and dead ends (no edges to relax) are not counted. Both
searches count in the same weight adapter, so their numbers are directly comparable.

Outcomes:
  - source == target     -> path [source], cost 0, expanded 0
  - unreachable target   -> path None, cost inf, expanded still reported
  - invalid input        -> ValueError (wrong graph type, unknown node, or an edge whose cost
                            is not a finite number >= 0)
"""
import heapq
import itertools
import math
import time

import networkx as nx

from src.astar import SearchResult


class _EdgeWeight:
    """Adapt an edge-cost function to a whole hop u -> v, recording which nodes get expanded.

    The call signature is the one NetworkX uses for MultiDiGraph weight functions.
    """

    def __init__(self, cost_fn):
        self.cost_fn = cost_fn
        self.expanded = set()

    def __call__(self, u, v, edges) -> float:
        self.expanded.add(u)
        cheapest = math.inf
        for attrs in edges.values():
            cost = self.cost_fn(attrs)
            # NaN fails this comparison too.
            if cost is None or not 0 <= cost < math.inf:
                raise ValueError(
                    f"cost of edge {u!r} -> {v!r} must be a finite number >= 0, got {cost!r}"
                )
            cheapest = min(cheapest, cost)
        return cheapest


def _validate(G, source, target):
    if not (G.is_directed() and G.is_multigraph()):
        raise ValueError(f"graph must be a directed multigraph, got {type(G).__name__}")
    for name, node in (("source", source), ("target", target)):
        if node not in G:
            raise ValueError(f"{name} node {node!r} is not in the graph")


def _run(search, G, source, target, cost_fn) -> SearchResult:
    """Validate the inputs, run and time one search, and package its result."""
    _validate(G, source, target)
    if source == target:
        return SearchResult(path=[source], cost=0.0, expanded=0)
    weight = _EdgeWeight(cost_fn)
    start = time.perf_counter()
    path, cost = search(G, source, target, weight)
    runtime_s = time.perf_counter() - start
    return SearchResult(path, float(cost), len(weight.expanded), runtime_s)


def _nx_search(G, source, target, weight):
    try:
        cost, path = nx.single_source_dijkstra(G, source, target, weight=weight)
    except nx.NetworkXNoPath:
        return None, math.inf
    return path, cost


def _ucs_search(G, source, target, weight):
    order = itertools.count()  # breaks cost ties, so node ids are never compared
    frontier = [(0.0, next(order), source)]
    best = {source: 0.0}
    parent = {source: None}
    closed = set()

    while frontier:
        g, _, node = heapq.heappop(frontier)
        if node in closed:
            continue  # stale entry: a cheaper path to this node was already processed
        closed.add(node)
        if node == target:  # tested on pop, not on push, so g is optimal
            return _reconstruct(parent, target), g
        for neighbour, edges in G.adj[node].items():
            new_g = g + weight(node, neighbour, edges)
            if neighbour not in best or new_g < best[neighbour]:
                best[neighbour] = new_g
                parent[neighbour] = node
                heapq.heappush(frontier, (new_g, next(order), neighbour))
    return None, math.inf


def _reconstruct(parent, target):
    path = [target]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    path.reverse()
    return path


def dijkstra_route(G, source, target, cost_fn) -> SearchResult:
    """Cheapest route under cost_fn(edge_attrs), found by NetworkX Dijkstra."""
    return _run(_nx_search, G, source, target, cost_fn)


def ucs_route(G, source, target, cost_fn) -> SearchResult:
    """Cheapest route under cost_fn(edge_attrs), found by our own uniform-cost search."""
    return _run(_ucs_search, G, source, target, cost_fn)


def shortest_distance_route(G, source, target) -> SearchResult:
    """Distance-only baseline: the shortest route by length, with cost in metres."""
    return dijkstra_route(G, source, target, lambda edge: edge.get("length"))

"""Baselines, implemented with NetworkX (allowed by the brief: libraries for baselines).

1. shortest_distance_route  - plain shortest path by length. The route-quality baseline:
                              "what would a normal map app give you?"
2. dijkstra_route(cost_fn)  - library Dijkstra on ANY edge-cost function. Use it as an
                              independent oracle: with the same cost function, your A* must
                              return the same total cost.

For node-expansion counts, run your own A* with a zero heuristic: that IS uniform-cost
search, instrumented the same way, so the comparison of expanded nodes is fair.
"""
import networkx as nx


def _multi_weight(cost_fn):
    """Adapt an edge-cost function to NetworkX's MultiDiGraph weight signature."""
    def weight(u, v, edges):
        return min(cost_fn(d) for d in edges.values())
    return weight


def dijkstra_route(G, source, target, cost_fn):
    """Return (path, total_cost) or (None, inf) if target is unreachable."""
    try:
        cost, path = nx.single_source_dijkstra(G, source, target, weight=_multi_weight(cost_fn))
        return path, cost
    except nx.NetworkXNoPath:
        return None, float("inf")


def shortest_distance_route(G, source, target):
    """Distance-only baseline: (path, length_m)."""
    return dijkstra_route(G, source, target, lambda d: d["length"])

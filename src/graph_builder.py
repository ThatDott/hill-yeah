"""Graph contract shared by routing and analysis.

The graph is a networkx MultiDiGraph (what OSMnx returns):
  node attrs : x (lon), y (lat), elevation (m)
  edge attrs : length (m), rise (m), grade (rise/length)

MultiDiGraph means there can be several parallel edges u->v (e.g. two roads joining the
same intersections). Routing code must use the cheapest one; edge_options() helps.
"""
from src.geo import haversine_m


def edge_options(G, u, v):
    """All parallel edge-attribute dicts for u->v."""
    return list(G.get_edge_data(u, v, default={}).values())


def nearest_node(G, lat: float, lon: float):
    """Closest graph node to a coordinate (brute force; fine for a few thousand nodes)."""
    return min(G.nodes, key=lambda n: haversine_m(lat, lon, G.nodes[n]["y"], G.nodes[n]["x"]))


def path_edges(G, path, weight_fn):
    """For a node path, return the edge dict actually used on each hop (the cheapest parallel edge)."""
    used = []
    for u, v in zip(path[:-1], path[1:]):
        used.append(min(edge_options(G, u, v), key=weight_fn))
    return used


def path_length_m(G, path) -> float:
    """Total horizontal length of a node path (metres), using the shortest parallel edge."""
    return sum(e["length"] for e in path_edges(G, path, lambda e: e["length"]))

"""Prepared road-graph contract and helpers shared by routing and analysis.

Graphs are NetworkX MultiDiGraphs. Nodes use OSMnx coordinates (``x`` longitude,
``y`` latitude) and a prepared graph also has finite ``elevation`` in metres. Every
prepared directed edge has ``length``/``distance_m`` in metres, ``rise`` in metres,
and directed ``grade`` (rise / distance). Additional preparation fields and optional
OSMnx ``geometry`` are retained unchanged.

Parallel directed edges are valid. Helpers expose all edge attributes for a hop and
select the minimum-weight edge when a path needs one concrete edge per hop.
"""
from src.geo import haversine_m


def edge_options(G, u, v):
    """Return all parallel edge-attribute dicts for the directed hop ``u -> v``.

    An absent hop returns an empty list. A MultiDiGraph's edge keys are intentionally
    omitted because routing and analysis consume edge attributes, not OSMnx IDs.
    """
    return list(G.get_edge_data(u, v, default={}).values())


def nearest_node(G, lat: float, lon: float):
    """Return the node geographically closest to ``(lat, lon)``.

    Uses a linear scan, which is sufficient for the study-area graphs. Raises
    ``ValueError`` for an empty graph.
    """
    if G.number_of_nodes() == 0:
        raise ValueError("cannot find nearest node in an empty graph")
    return min(
        G.nodes,
        key=lambda n: haversine_m(lat, lon, G.nodes[n]["y"], G.nodes[n]["x"]),
    )


def path_edges(G, path, weight_fn):
    """Return the minimum-weight edge attributes for each directed path hop.

    ``weight_fn`` receives one edge-attribute dict. The resulting list has one entry
    per hop; paths with parallel edges resolve each hop independently.
    """
    used = []
    for u, v in zip(path[:-1], path[1:]):
        used.append(min(edge_options(G, u, v), key=weight_fn))
    return used


def path_length_m(G, path) -> float:
    """Return total horizontal path length in metres.

    For each hop, the shortest parallel edge is used.
    """
    return sum(e["length"] for e in path_edges(G, path, lambda e: e["length"]))

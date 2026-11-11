"""Small geographic helpers shared by the routing code.

Distances are in metres. Coordinates follow the OSMnx convention:
node attribute "y" = latitude, "x" = longitude (degrees).
"""
import math

EARTH_RADIUS_M = 6_371_008.8  # mean Earth radius, same value OSMnx uses


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (straight-line on the globe) distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def node_distance_m(G, a, b) -> float:
    """Straight-line distance between two graph nodes, in metres."""
    na, nb = G.nodes[a], G.nodes[b]
    return haversine_m(na["y"], na["x"], nb["y"], nb["x"])

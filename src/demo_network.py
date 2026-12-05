"""Mock "demo" network: designed so each hill setting picks a different route.

    python -m src.demo_network        # regenerate data/demo/demo_network.json

Real Mintal is too gentle to show the hill setting or the harder ratings, so this network
is built for demonstration. The roads are fictional; coordinates only lay the routes out
near Mintal so they can be drawn on a map.

Layout: a hub (Campus Gate) with four spokes, one per distance (2 km, 5K, 10K, half
marathon). Each spoke offers three separate routes between the hub and its destination:

  steep    shortest, over a steep hill
  rolling  slightly longer, over a gentle rise
  flat     longest, almost no climbing

Route cost is length + w * metres climbed, and the lengths and climbs below are chosen so
that w = 0 picks steep, w = 1 (low) picks rolling and w = 5 (high) picks flat on every spoke.
Hills are symmetric (up, then down to the start elevation), so both directions behave alike.
"""
import json
import math

import config
from src.geo import haversine_m

HUB = ("demo_campus_gate", "Campus Gate")
HUB_LAT, HUB_LON = 7.0900, 125.5010   # same centre as the Mintal study area
BASE_ELEVATION = 100.0                # every hub and destination sits at this height
STRAIGHT_RATIO = 0.6                  # straight-line distance / route length along a spoke
BULGE = 0.08                          # sideways spread of the rolling and flat routes

# Spoke: (destination id, name, bearing in degrees, routes).
# Route: (kind, length m, climb m, hill grade). Grade None = a gentle rise over the whole route.
SPOKES = [
    ("demo_campus_loop", "Campus Loop Point (2 km)", 90, [
        ("steep", 2000, 120, 0.15), ("rolling", 2050, 40, None), ("flat", 2200, 2, None)]),
    ("demo_5k_turnaround", "5K Turnaround", 180, [
        ("steep", 5000, 150, 0.10), ("rolling", 5050, 60, None), ("flat", 5300, 5, None)]),
    ("demo_10k_turnaround", "10K Turnaround", 270, [
        ("steep", 10000, 250, 0.10), ("rolling", 10100, 80, None), ("flat", 10400, 5, None)]),
    ("demo_half_marathon", "Half Marathon Point (21.1 km)", 0, [
        ("steep", 21100, 500, 0.10), ("rolling", 21250, 120, None), ("flat", 21700, 10, None)]),
]
SIDE = {"steep": 0.0, "rolling": 1.0, "flat": -1.0}  # which side of the spoke a route bulges


def segments(length, climb, grade):
    """Split a route into (length m, elevation change m) pieces: up, then back down."""
    if grade is None:
        return [(length / 2, climb), (length / 2, -climb)]
    hill = climb / grade                       # length of each hill side at that grade
    flat = (length - 2 * hill) / 2             # flat lead-in and lead-out
    if flat < 0:
        raise ValueError(f"a {climb} m climb at {grade:.0%} does not fit in {length} m")
    pieces = [(flat, 0.0), (hill, climb), (hill, -climb), (flat, 0.0)]
    return [p for p in pieces if p[0] > 0]


def offset(north_m, east_m):
    """Hub position moved by the given metres, as (lat, lon)."""
    lat = HUB_LAT + north_m / 111_320
    lon = HUB_LON + east_m / (111_320 * math.cos(math.radians(HUB_LAT)))
    return round(lat, 7), round(lon, 7)


def position(bearing, along_m, side_m):
    """Point `along_m` out along a bearing from the hub, shifted `side_m` to its left."""
    b = math.radians(bearing)
    north = along_m * math.cos(b) - side_m * math.sin(b)
    east = along_m * math.sin(b) + side_m * math.cos(b)
    return offset(north, east)


def build():
    """Return the network as a dict in the toy-network JSON format, plus its landmarks."""
    nodes = [{"id": HUB[0], "y": HUB_LAT, "x": HUB_LON, "elevation": BASE_ELEVATION}]
    edges, landmarks = [], [_landmark(HUB[0], HUB[1], HUB_LAT, HUB_LON)]
    pairs = {}

    for dest, name, bearing, routes in SPOKES:
        steep_length = routes[0][1]
        dest_lat, dest_lon = position(bearing, steep_length * STRAIGHT_RATIO, 0)
        nodes.append({"id": dest, "y": dest_lat, "x": dest_lon, "elevation": BASE_ELEVATION})
        landmarks.append(_landmark(dest, name, dest_lat, dest_lon))
        pairs[dest.removeprefix("demo_")] = [HUB[0], dest]

        for kind, length, climb, grade in routes:
            prev, done, elevation = HUB[0], 0.0, BASE_ELEVATION
            pieces = segments(length, climb, grade)
            for i, (piece, change) in enumerate(pieces):
                done += piece
                elevation += change
                last = i == len(pieces) - 1
                node = dest if last else f"{dest}_{kind}_{i + 1}"
                if not last:
                    # Spread along the spoke, bulging sideways so the three routes stay apart.
                    side = SIDE[kind] * BULGE * length * math.sin(math.pi * done / length)
                    lat, lon = position(bearing, done * steep_length / length * STRAIGHT_RATIO,
                                        side)
                    nodes.append({"id": node, "y": lat, "x": lon,
                                  "elevation": round(elevation, 3)})
                edges.append({"u": prev, "v": node, "length": round(piece, 3),
                              "bidirectional": True})
                prev = node

    _check_straight_line(nodes, edges)
    return {
        "schema_version": 1,
        "description": ("Mock demo network: fictional roads laid out near Mintal, built by "
                        "src/demo_network.py so each hill setting picks a different route. "
                        "Edge length >= straight-line distance, so A* stays exact."),
        "nodes": nodes,
        "edges": edges,
        "landmarks": landmarks,
        "pairs": pairs,
    }


def _landmark(node_id, name, lat, lon):
    return {"id": node_id, "name": name, "area": "demo", "lat": lat, "lon": lon,
            "node_ids": {"running": node_id}}


def _check_straight_line(nodes, edges):
    """A* needs every road at least as long as the straight line between its ends."""
    where = {n["id"]: (n["y"], n["x"]) for n in nodes}
    for e in edges:
        straight = haversine_m(*where[e["u"]], *where[e["v"]])
        if straight > e["length"]:
            raise ValueError(f"edge {e['u']}->{e['v']} is shorter than its straight line")


def main():
    config.DEMO_GRAPH.parent.mkdir(parents=True, exist_ok=True)
    with open(config.DEMO_GRAPH, "w") as f:
        json.dump(build(), f, indent=1)
        f.write("\n")
    print(f"wrote {config.DEMO_GRAPH}")


if __name__ == "__main__":
    main()

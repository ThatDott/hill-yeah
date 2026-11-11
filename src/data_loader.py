"""Get road networks (OpenStreetMap via OSMnx) and attach elevations (DEM raster).

Usage (needs internet for OSM, and the DEM file in data/raw/):
    python -m src.data_loader mintal running

The toy graph (data/toy/toy_mintal.json) needs neither and is what the tests use.

NOTE: written against the OSMnx 2.x API. Untested against live OSM data at the time
it was scaffolded - run it once and fix anything that has changed.
"""
import json
import sys

import networkx as nx

import config


def download_network(area: str, activity: str):
    """Download the OSM road network for a study area as an OSMnx MultiDiGraph."""
    import osmnx as ox  # imported here so the toy graph works without OSMnx installed

    spec = config.STUDY_AREAS[area]
    G = ox.graph_from_point(
        spec["center"],
        dist=spec["dist"],
        network_type=config.NETWORK_TYPE[activity],
        simplify=True,  # merges chains of tiny edges -> longer edges -> less grade noise
    )
    return G


def add_elevations(G, dem_path=config.DEM_PATH):
    """Attach an 'elevation' attribute (metres) to every node from a local DEM raster."""
    import osmnx as ox

    return ox.elevation.add_node_elevations_raster(G, str(dem_path))


def build_and_save(area: str, activity: str):
    """Download + elevations + grades, then save to data/processed/<area>_<activity>.graphml."""
    import osmnx as ox
    from src.preprocessing import prepare_graph

    G = download_network(area, activity)
    G = add_elevations(G)
    G, report = prepare_graph(G)
    out = config.DATA_PROCESSED / f"{area}_{activity}.graphml"
    ox.save_graphml(G, out)
    print(f"saved {out}: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    print("preprocessing report:", report)
    return out


def load_processed(area: str, activity: str):
    """Load a graph saved by build_and_save()."""
    import osmnx as ox

    return ox.load_graphml(config.DATA_PROCESSED / f"{area}_{activity}.graphml")


def load_toy_graph(path=config.TOY_GRAPH):
    """Load the hand-built toy network as a MultiDiGraph with the same attributes as OSMnx.

    Node attrs: x (lon), y (lat), elevation (may be None = missing)
    Edge attrs: length (m)
    """
    with open(path) as f:
        data = json.load(f)
    G = nx.MultiDiGraph(name="toy_mintal")
    for n in data["nodes"]:
        G.add_node(n["id"], x=n["x"], y=n["y"], elevation=n["elevation"])
    for e in data["edges"]:
        G.add_edge(e["u"], e["v"], length=e["length"])
        if e.get("bidirectional", True):
            G.add_edge(e["v"], e["u"], length=e["length"])
    return G


if __name__ == "__main__":
    area_arg = sys.argv[1] if len(sys.argv) > 1 else "mintal"
    activity_arg = sys.argv[2] if len(sys.argv) > 2 else "running"
    build_and_save(area_arg, activity_arg)

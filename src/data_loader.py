"""Get road networks (OpenStreetMap via OSMnx) and attach elevations (DEM raster).

Usage:
    python -m src.data_loader mintal running --raw-only
    python -m src.data_loader mintal running --raw-only --refresh
    python -m src.data_loader mintal running

The raw OSM graph is cached in data/raw/ with a JSON sidecar describing the query,
download date, study-area boundary and validation report. The toy graph
(data/toy/toy_mintal.json) needs neither OSMnx nor a network connection and is what
the unit tests use.
"""
import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import networkx as nx

import config


class NetworkDownloadError(RuntimeError):
    """Raised when OSM data cannot be downloaded."""


class GraphValidationError(ValueError):
    """Raised when a downloaded or cached graph fails validation."""


def _validate_choice(area, activity):
    if area not in config.STUDY_AREAS:
        raise ValueError(f"unknown study area: {area!r}")
    if activity not in config.NETWORK_TYPE:
        raise ValueError(f"unknown activity: {activity!r}")


def raw_graph_path(area, activity):
    """Path to the cached raw GraphML file for an area/activity pair."""
    _validate_choice(area, activity)
    return config.DATA_RAW / f"{area}_{activity}{config.RAW_GRAPH_SUFFIX}"


def raw_metadata_path(area, activity):
    """Path to the raw-cache metadata sidecar."""
    _validate_choice(area, activity)
    return config.DATA_RAW / f"{area}_{activity}{config.RAW_METADATA_SUFFIX}"


def processed_graph_path(area, activity):
    """Path to the processed GraphML file for an area/activity pair."""
    _validate_choice(area, activity)
    return config.DATA_PROCESSED / f"{area}_{activity}.graphml"


def processed_report_path(area, activity):
    """Path to the preprocessing report sidecar."""
    _validate_choice(area, activity)
    return config.DATA_PROCESSED / f"{area}_{activity}.json"


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).lower() == "true"


def split_bbox(bbox, tiles, overlap_m=config.TILE_OVERLAP_M):
    """Cut a (west, south, east, north) box into `tiles` west-to-east strips.

    Neighbouring strips overlap by `overlap_m`, so a road crossing a seam is
    downloaded whole in at least one strip and the strips join at shared OSM nodes.
    """
    west, south, east, north = bbox
    if tiles == 1:
        return [list(bbox)]
    pad = overlap_m / 2 / (111_320 * math.cos(math.radians((south + north) / 2)))
    width = (east - west) / tiles
    strips = []
    for i in range(tiles):
        left = west + i * width - (pad if i > 0 else 0)
        right = west + (i + 1) * width + (pad if i < tiles - 1 else 0)
        strips.append([round(left, 6), south, round(right, 6), north])
    return strips


def build_query(area, activity):
    """Return the exact OSMnx query parameters used for a raw graph."""
    _validate_choice(area, activity)
    spec = config.STUDY_AREAS[area]
    return {
        "schema_version": config.RAW_CACHE_SCHEMA,
        "area": area,
        "activity": activity,
        "api": "osmnx.graph_from_bbox",
        "bbox": list(spec["bbox"]),  # (west, south, east, north)
        "tiles": split_bbox(spec["bbox"], spec.get("tiles", 1)),
        "network_type": config.NETWORK_TYPE[activity],
        "custom_filter": config.CUSTOM_FILTERS.get(activity),
        "simplify": True,
    }


def _describe_query(query):
    return (
        f"api={query['api']} bbox={query['bbox']} tiles={len(query['tiles'])} "
        f"network_type={query['network_type']} "
        f"custom_filter={query['custom_filter']!r} simplify={query['simplify']}"
    )


def download_network(area: str, activity: str):
    """Download the OSM road network for a study area as an OSMnx MultiDiGraph."""
    query = build_query(area, activity)
    try:
        import osmnx as ox

        if len(query["tiles"]) == 1:
            return ox.graph_from_bbox(
                tuple(query["bbox"]),
                network_type=query["network_type"],
                simplify=query["simplify"],
                custom_filter=query["custom_filter"],
            )
        # Download each tile unsimplified, join them on shared OSM node ids, then
        # simplify once so no road is split at a tile seam.
        parts = [
            ox.graph_from_bbox(
                tuple(tile),
                network_type=query["network_type"],
                simplify=False,
                retain_all=True,
                custom_filter=query["custom_filter"],
            )
            for tile in query["tiles"]
        ]
        G = nx.compose_all(parts)
        if query["simplify"]:
            G = ox.simplify_graph(G)
        return ox.truncate.largest_component(G)
    except Exception as exc:
        raise NetworkDownloadError(
            f"failed to download OSM network for {area}/{activity} "
            f"({_describe_query(query)}): {type(exc).__name__}: {exc}"
        ) from exc


def validate_network(G, area="mintal", activity="running", data=None, strict=True):
    """Check that the graph is non-empty and covers the predefined landmarks."""
    from src.landmarks import route_pair, validate_landmarks

    nodes = G.number_of_nodes()
    edges = G.number_of_edges()
    report = {
        "area": area,
        "activity": activity,
        "nodes": nodes,
        "edges": edges,
        "has_nodes": nodes > 0,
        "has_edges": edges > 0,
    }
    if report["has_nodes"] and report["has_edges"]:
        report["landmarks"] = validate_landmarks(G, area, activity, data, strict=False)
        report["route_pairs_connected"] = {}
        for pair_name in ("hilly_demo", "flat_test"):
            try:
                u, v = route_pair(pair_name, G, area, activity, data)
                report["route_pairs_connected"][pair_name] = nx.has_path(G, u, v)
            except KeyError:
                report["route_pairs_connected"][pair_name] = None
    else:
        report["landmarks"] = None
        report["route_pairs_connected"] = None
    report["ok"] = (
        report["has_nodes"]
        and report["has_edges"]
        and report["landmarks"] is not None
        and report["landmarks"]["ok"]
    )
    if strict and not report["ok"]:
        raise GraphValidationError(f"graph validation failed: {report}")
    return report


def validate_processed_graph(G, area="mintal", activity="running", data=None, strict=True):
    """Check that preprocessing produced finite, bounded edge metrics."""
    from src.landmarks import route_pair
    from src.preprocessing import find_missing_elevations

    missing = find_missing_elevations(G)
    invalid_edges = []
    for u, v, k, edge in G.edges(keys=True, data=True):
        values = {}
        for name in ("length", "distance_m", "rise", "grade", "grade_raw"):
            value = _finite_float(edge.get(name))
            values[name] = value
            if value is None:
                invalid_edges.append(
                    {"u": u, "v": v, "key": k, "reason": f"missing_{name}"}
                )
        if values["grade"] is not None and abs(values["grade"]) > config.GRADE_CLIP + 1e-9:
            invalid_edges.append({"u": u, "v": v, "key": k, "reason": "grade_out_of_bounds"})

    route_pairs_connected = {}
    for pair_name in ("hilly_demo", "flat_test"):
        try:
            u, v = route_pair(pair_name, G, area, activity, data)
            route_pairs_connected[pair_name] = nx.has_path(G, u, v)
        except (KeyError, nx.NetworkXError):
            route_pairs_connected[pair_name] = None

    report = {
        "missing_elevations": missing,
        "invalid_edges": invalid_edges,
        "route_pairs_connected": route_pairs_connected,
        "grade_clip": config.GRADE_CLIP,
        "grade_anomaly_limit": config.GRADE_ANOMALY_LIMIT,
        "min_reliable_edge_m": config.MIN_RELIABLE_EDGE_M,
        "ok": (
            not missing
            and not invalid_edges
            and all(connected is True for connected in route_pairs_connected.values())
        ),
    }
    if strict and not report["ok"]:
        raise GraphValidationError(f"processed graph validation failed: {report}")
    return report


def _finite_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _atomic_write_json(path, payload):
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    tmp.replace(path)


def _atomic_save_graphml(ox, G, path):
    tmp = path.with_name(path.name + ".tmp")
    ox.save_graphml(G, tmp)
    tmp.replace(path)


def cache_raw_network(G, area, activity, query, validation=None, downloaded_on=None):
    """Save a raw graph and its query/date/boundary metadata to data/raw/."""
    _validate_choice(area, activity)
    config.DATA_RAW.mkdir(parents=True, exist_ok=True)
    spec = config.STUDY_AREAS[area]
    metadata = {
        "schema_version": config.RAW_CACHE_SCHEMA,
        "area": area,
        "activity": activity,
        "source": "OpenStreetMap via OSMnx",
        "downloaded_on": downloaded_on or datetime.now(timezone.utc).date().isoformat(),
        "query": query,
        "query_description": _describe_query(query),
        "study_area": {"bbox": list(spec["bbox"])},
        "graph_file": raw_graph_path(area, activity).name,
        "node_count": G.number_of_nodes(),
        "edge_count": G.number_of_edges(),
        "validation": validation,
    }
    import osmnx as ox

    _atomic_save_graphml(ox, G, raw_graph_path(area, activity))
    _atomic_write_json(raw_metadata_path(area, activity), metadata)
    return metadata


def load_raw_metadata(area, activity):
    """Load the metadata sidecar for a cached raw graph."""
    path = raw_metadata_path(area, activity)
    if not path.exists():
        raise FileNotFoundError(f"no raw metadata for {area}/{activity} at {path}")
    with open(path) as f:
        return json.load(f)


def load_raw_network(area, activity):
    """Load a cached raw graph without contacting OpenStreetMap."""
    path = raw_graph_path(area, activity)
    if not path.exists():
        raise FileNotFoundError(
            f"no cached raw graph for {area}/{activity} at {path}; "
            f"run 'python -m src.data_loader {area} {activity} --raw-only'"
        )
    import osmnx as ox

    return ox.load_graphml(path)


def _cache_is_current(area, activity):
    if not raw_graph_path(area, activity).exists():
        return False
    if not raw_metadata_path(area, activity).exists():
        return False
    try:
        metadata = load_raw_metadata(area, activity)
    except (OSError, json.JSONDecodeError):
        return False
    return (
        metadata.get("schema_version") == config.RAW_CACHE_SCHEMA
        and metadata.get("query") == build_query(area, activity)
    )


def ensure_raw_network(area, activity, refresh=False):
    """Return a validated raw graph, downloading and caching it when needed."""
    _validate_choice(area, activity)
    if not refresh and _cache_is_current(area, activity):
        return load_raw_network(area, activity)
    G = download_network(area, activity)
    validation = validate_network(G, area, activity, strict=True)
    cache_raw_network(G, area, activity, build_query(area, activity), validation)
    return G


def add_elevations(G, dem_path=None):
    """Attach an 'elevation' attribute (metres) to every node from a local DEM raster."""
    path = Path(dem_path) if dem_path is not None else config.DEM_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"no DEM raster at {path}; run 'python -m src.dem' or set config.DEM_PATH"
        )
    import osmnx as ox
    import rasterio

    with rasterio.open(path) as raster:
        if raster.crs is None or raster.crs.to_epsg() != 4326:
            raise ValueError(f"DEM raster must use EPSG:4326, got {raster.crs}")
        west, south, east, north = raster.bounds
    for n, data in G.nodes(data=True):
        x = _finite_float(data.get("x"))
        y = _finite_float(data.get("y"))
        if x is None or y is None or not (west <= x <= east and south <= y <= north):
            raise ValueError(f"node {n} at ({x}, {y}) is outside the DEM bounds")

    G = ox.elevation.add_node_elevations_raster(
        G, str(path), band=1, cpus=config.DEM_SAMPLE_CPUS
    )
    for data in G.nodes.values():
        if _finite_float(data.get("elevation")) is not None:
            data["elevation_source"] = "dem"
    return G


def build_and_save(area: str, activity: str, raw_only: bool = False, refresh: bool = False):
    """Cache the raw graph, then optionally add elevations/grades and save processed."""
    G = ensure_raw_network(area, activity, refresh=refresh)
    graph_path = raw_graph_path(area, activity)
    metadata = load_raw_metadata(area, activity)
    print(f"raw graph {graph_path}: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    print(f"raw metadata {raw_metadata_path(area, activity)}")
    print("validation:", metadata["validation"])
    if raw_only:
        return graph_path

    import osmnx as ox
    from src.preprocessing import prepare_graph

    G = add_elevations(G)
    G, report = prepare_graph(G, area, activity)
    report["validation"] = validate_processed_graph(G, area, activity, strict=True)
    report["raw_network"] = {
        "graph_file": graph_path.name,
        "metadata_file": raw_metadata_path(area, activity).name,
        "downloaded_on": metadata["downloaded_on"],
        "query": metadata["query"],
    }
    if config.DEM_METADATA_PATH.exists():
        with open(config.DEM_METADATA_PATH) as f:
            report["dem"] = json.load(f)
    else:
        report["dem"] = {"path": str(config.DEM_PATH), "metadata": None}

    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    out = processed_graph_path(area, activity)
    _atomic_save_graphml(ox, G, out)
    report_path = processed_report_path(area, activity)
    _atomic_write_json(report_path, report)
    print(f"saved {out}: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
    print(f"preprocessing report {report_path}:", report)
    return out


def load_processed(area: str, activity: str, strict: bool = True):
    """Load a graph saved by build_and_save()."""
    import osmnx as ox

    path = processed_graph_path(area, activity)
    if not path.exists():
        raise FileNotFoundError(
            f"no processed graph for {area}/{activity} at {path}; "
            f"run 'python -m src.data_loader {area} {activity}'"
        )
    if strict:
        report_path = processed_report_path(area, activity)
        if not report_path.exists():
            raise FileNotFoundError(
                f"no preprocessing report for {area}/{activity} at {report_path}; "
                f"rebuild with 'python -m src.data_loader {area} {activity}'"
            )
        with open(report_path) as f:
            report = json.load(f)
        if report.get("schema_version") != config.PROCESSED_CACHE_SCHEMA:
            raise GraphValidationError(
                f"unsupported processed schema in {report_path}: "
                f"{report.get('schema_version')!r}"
            )
    G = ox.load_graphml(
        path,
        node_dtypes={
            "elevation": float,
            "elevation_filled": _as_bool,
            "elevation_source": str,
        },
        edge_dtypes={
            "distance_m": float,
            "grade": float,
            "grade_clipped": _as_bool,
            "grade_raw": float,
            "length": float,
            "rise": float,
        },
    )
    if strict:
        report_area = report.get("area")
        report_activity = report.get("activity")
        if report_area == area and report_activity == activity:
            validate_processed_graph(G, area, activity, strict=True)
    return G


def load_toy_graph(path=config.TOY_GRAPH):
    """Load the hand-built toy network as a MultiDiGraph with the same attributes as OSMnx.

    Node attrs: x (lon), y (lat), elevation (may be None = missing)
    Edge attrs: length (m)
    """
    with open(path) as f:
        data = json.load(f)
    if data.get("schema_version") != 1:
        raise GraphValidationError(
            f"unsupported toy graph schema in {path}: {data.get('schema_version')!r}"
        )
    G = nx.MultiDiGraph(name="toy_mintal")
    for n in data["nodes"]:
        G.add_node(n["id"], x=n["x"], y=n["y"], elevation=n["elevation"])
    for e in data["edges"]:
        G.add_edge(e["u"], e["v"], length=e["length"])
        if e.get("bidirectional", True):
            G.add_edge(e["v"], e["u"], length=e["length"])
    return G


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("area", nargs="?", default="mintal")
    parser.add_argument("activity", nargs="?", default="running")
    parser.add_argument("--raw-only", action="store_true", help="cache the raw graph only")
    parser.add_argument("--refresh", action="store_true", help="force a fresh OSM download")
    args = parser.parse_args(argv)
    return build_and_save(args.area, args.activity, raw_only=args.raw_only, refresh=args.refresh)


if __name__ == "__main__":
    main()

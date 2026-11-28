"""Fixed study-area landmarks and their mapping to road-network nodes.

Landmarks are stored in ``data/processed/landmarks.json``. Coordinates are stable;
``node_ids`` are a snapshot from one OSM download and are re-resolved at runtime with
``src.graph_builder.nearest_node`` so a re-downloaded graph still works.
"""
import argparse
import json
import warnings

import config
from src.geo import haversine_m
from src.graph_builder import nearest_node


def _data(data):
    return data if data is not None else load_landmarks()


def load_landmarks(path=config.LANDMARKS_FILE):
    """Load the landmark file."""
    with open(path) as f:
        return json.load(f)


def landmarks_for(area, data=None):
    """Return all landmarks in one study area."""
    return [lm for lm in _data(data)["landmarks"] if lm["area"] == area]


def get_landmark(landmark_id, data=None):
    """Return one landmark by its stable ID."""
    for lm in _data(data)["landmarks"]:
        if lm["id"] == landmark_id:
            return lm
    raise KeyError(landmark_id)


def resolve_landmarks(G, area="mintal", activity="running", data=None, warn_on_drift=True):
    """Snap every landmark in `area` to a node of the loaded graph `G`.

    Each result adds `node_id`, `node_distance_m`, `snapshot_node_id` and
    `snapshot_match` (None when no snapshot ID has been recorded yet).
    """
    resolved = []
    for lm in landmarks_for(area, data):
        node = nearest_node(G, lm["lat"], lm["lon"])
        snapshot = lm.get("node_ids", {}).get(activity)
        match = None if snapshot is None else snapshot == node
        if match is False and warn_on_drift:
            warnings.warn(
                f"landmark {lm['id']}: snapshot node {snapshot} differs from "
                f"resolved node {node} for {area}/{activity}"
            )
        item = dict(lm)
        item["node_id"] = node
        item["node_distance_m"] = haversine_m(
            lm["lat"], lm["lon"], G.nodes[node]["y"], G.nodes[node]["x"]
        )
        item["snapshot_node_id"] = snapshot
        item["snapshot_match"] = match
        resolved.append(item)
    return resolved


def validate_landmarks(G, area="mintal", activity="running", data=None, strict=True):
    """Check landmark count, snapping distance, snapshot IDs and the flat-test pair."""
    resolved = resolve_landmarks(G, area, activity, data, warn_on_drift=False)
    pair = _data(data).get("pairs", {}).get("flat_test", [])
    by_id = {item["id"]: item for item in resolved}
    max_snap = max((item["node_distance_m"] for item in resolved), default=float("inf"))
    report = {
        "area": area,
        "activity": activity,
        "landmark_count": len(resolved),
        "count_ok": len(resolved) >= 10,
        "max_snap_distance_m": max_snap,
        "snap_ok": max_snap <= config.LANDMARK_SNAP_MAX_M,
        "invalid_snapshot_ids": [
            item["id"]
            for item in resolved
            if item["snapshot_node_id"] is not None and item["snapshot_node_id"] not in G.nodes
        ],
        "drifted_ids": [item["id"] for item in resolved if item["snapshot_match"] is False],
        "pending_snapshot_ids": sum(
            1 for item in resolved if item["snapshot_node_id"] is None
        ),
        "flat_pair_present": len(pair) == 2 and all(i in by_id for i in pair),
    }
    report["flat_pair_nodes_valid"] = report["flat_pair_present"] and all(
        by_id[i]["node_id"] in G.nodes for i in pair
    )
    report["ok"] = (
        report["count_ok"]
        and report["snap_ok"]
        and report["flat_pair_nodes_valid"]
        and not report["invalid_snapshot_ids"]
    )
    if strict and not report["ok"]:
        raise ValueError(f"landmark validation failed: {report}")
    return report


def toy_landmarks(G):
    """Landmark data for the toy network: one landmark ("lm_<node>") on every node."""
    return {
        "landmarks": [
            {
                "id": f"lm_{node}",
                "name": f"Toy node {node}",
                "area": "toy",
                "lat": attrs["y"],
                "lon": attrs["x"],
                "node_ids": {"running": node},
            }
            for node, attrs in G.nodes(data=True)
        ],
        "pairs": {},
    }


def route_pair(pair_name, G, area="mintal", activity="running", data=None):
    """Return the two node IDs for a named pair such as `hilly_demo` or `flat_test`."""
    data = _data(data)
    pair = data.get("pairs", {}).get(pair_name)
    if not pair or len(pair) != 2:
        raise KeyError(pair_name)
    nodes = {item["id"]: item["node_id"] for item in resolve_landmarks(G, area, activity, data)}
    return nodes[pair[0]], nodes[pair[1]]


def flat_area_report(G, data=None):
    """Check preprocessed edge grades inside the flat-test bbox; None if unavailable."""
    flat = _data(data).get("flat_area")
    if not flat:
        return None
    west, south, east, north = flat["bbox"]

    def inside(n):
        node = G.nodes[n]
        return west <= node["x"] <= east and south <= node["y"] <= north

    grades = [
        abs(d["grade"])
        for u, v, _, d in G.edges(keys=True, data=True)
        if "grade" in d and inside(u) and inside(v)
    ]
    if not grades:
        return None
    return {
        "edges": len(grades),
        "max_abs_grade": max(grades),
        "within_limit": max(grades) <= config.FLAT_GRADE_LIMIT,
    }


def refresh_node_ids(area="mintal", data=None, path=config.LANDMARKS_FILE, refresh=False):
    """Refresh nearest-node IDs from the cached raw OSM graphs.

    Downloads missing raw graphs on demand; does not need the DEM because only
    coordinates are used.
    """
    from src import data_loader

    data = _data(data)
    graphs = {
        activity: data_loader.ensure_raw_network(area, activity, refresh=refresh)
        for activity in config.NETWORK_TYPE
    }
    metadata = {
        activity: data_loader.load_raw_metadata(area, activity) for activity in graphs
    }
    for lm in landmarks_for(area, data):
        lm["node_ids"] = {
            activity: nearest_node(G, lm["lat"], lm["lon"])
            for activity, G in graphs.items()
        }
    data["node_id_source"] = {
        "method": "nearest_node() on cached raw graphs from data_loader.ensure_raw_network",
        "status": "snapshot",
        "download_dates": {
            activity: item["downloaded_on"] for activity, item in metadata.items()
        },
        "queries": {activity: item["query"] for activity, item in metadata.items()},
        "node_counts": {activity: G.number_of_nodes() for activity, G in graphs.items()},
        "note": "Runtime resolution still checks for drift against the loaded graph.",
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="refresh node IDs from cached raw graphs")
    parser.add_argument(
        "--refresh-download",
        action="store_true",
        help="force fresh OSM downloads before refreshing node IDs",
    )
    parser.add_argument("--area", default="mintal", help="study area to refresh")
    args = parser.parse_args(argv)
    data = load_landmarks()
    if args.refresh:
        data = refresh_node_ids(args.area, data, refresh=args.refresh_download)
    area = args.area
    print(
        f"{area}: {len(landmarks_for(area, data))} landmarks, "
        f"node IDs {data['node_id_source']['status']}, "
        f"pairs {sorted(data['pairs'])}"
    )


if __name__ == "__main__":
    main()

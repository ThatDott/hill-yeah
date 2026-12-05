import pytest

import config
from src import landmarks
from src.data_loader import load_toy_graph


def toy_data():
    nodes = [
        ("S", 7.09, 125.5),
        ("H1", 7.09, 125.502),
        ("H2", 7.09, 125.504),
        ("G", 7.09, 125.506),
        ("M", 7.0892, 125.504),
        ("F1", 7.0885, 125.501),
        ("F2", 7.0885, 125.503),
        ("F3", 7.0885, 125.505),
        ("D", 7.0912, 125.502),
        ("N", 7.0905, 125.505),
    ]
    return {
        "landmarks": [
            {
                "id": f"lm_{i}",
                "name": f"Landmark near {node}",
                "area": "toy",
                "lat": lat,
                "lon": lon,
                "node_ids": {"running": node},
            }
            for i, (node, lat, lon) in enumerate(nodes)
        ],
        "pairs": {"flat_test": ["lm_5", "lm_7"], "hilly_demo": ["lm_0", "lm_3"]},
        "flat_area": {
            "name": "toy flat strip",
            "bbox": [125.5005, 7.088, 125.5055, 7.089],
            "center": [7.0885, 125.503],
            "criterion": "abs(grade) <= 0.02",
            "verified": True,
        },
    }


def test_landmark_file_schema():
    data = landmarks.load_landmarks()
    items = data["landmarks"]
    assert len(items) >= 10
    assert len({item["id"] for item in items}) == len(items)
    west, south, east, north = data["study_area"]["mintal"]["bbox"]
    for item in items:
        assert {"id", "name", "area", "lat", "lon", "node_ids"} <= item.keys()
        assert set(item["node_ids"]) == set(config.NETWORK_TYPE)
        assert west <= item["lon"] <= east
        assert south <= item["lat"] <= north
    assert len(data["pairs"]["flat_test"]) == 2
    assert all(i in {item["id"] for item in items} for i in data["pairs"]["flat_test"])
    if "flat_area" in data:  # optional: a candidate flat bbox for flat_area_report
        assert data["flat_area"]["bbox"][0] < data["flat_area"]["bbox"][2]


def test_config_and_file_study_area_agree():
    data = landmarks.load_landmarks()
    assert config.LANDMARKS_FILE.exists()
    assert tuple(data["study_area"]["mintal"]["bbox"]) == config.STUDY_AREAS["mintal"]["bbox"]


def test_resolve_landmarks_snaps_to_toy_nodes(toy):
    resolved = landmarks.resolve_landmarks(toy, "toy", "running", data=toy_data())
    assert [item["node_id"] for item in resolved] == [
        "S", "H1", "H2", "G", "M", "F1", "F2", "F3", "D", "N"
    ]
    assert all(item["node_distance_m"] < 1e-6 for item in resolved)
    assert all(item["snapshot_match"] is True for item in resolved)


def test_resolve_landmarks_warns_on_drift(toy):
    data = toy_data()
    data["landmarks"][0]["node_ids"]["running"] = "G"
    with pytest.warns(UserWarning, match="snapshot node G"):
        resolved = landmarks.resolve_landmarks(toy, "toy", "running", data=data)
    assert resolved[0]["node_id"] == "S"
    assert resolved[0]["snapshot_match"] is False


def test_validate_landmarks_reports_drift_but_stays_valid(toy):
    data = toy_data()
    data["landmarks"][0]["node_ids"]["running"] = "G"
    report = landmarks.validate_landmarks(
        toy, "toy", "running", data=data, strict=False
    )
    assert report["ok"] is True
    assert report["landmark_count"] == 10
    assert report["drifted_ids"] == ["lm_0"]
    assert report["flat_pair_nodes_valid"] is True


def test_validate_landmarks_rejects_unknown_snapshot_node(toy):
    data = toy_data()
    data["landmarks"][0]["node_ids"]["running"] = 999999
    with pytest.raises(ValueError, match="landmark validation failed"):
        landmarks.validate_landmarks(toy, "toy", "running", data=data)


def test_route_pair_uses_resolved_nodes(toy):
    data = toy_data()
    assert landmarks.route_pair("flat_test", toy, "toy", "running", data) == ("F1", "F3")
    assert landmarks.route_pair("hilly_demo", toy, "toy", "running", data) == ("S", "G")


def test_flat_area_report(toy):
    data = toy_data()
    report = landmarks.flat_area_report(toy, data)
    assert report["edges"] == 4
    assert report["within_limit"] is True
    assert landmarks.flat_area_report(load_toy_graph(), data) is None

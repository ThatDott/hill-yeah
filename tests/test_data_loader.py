import json
import math
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

import networkx as nx
import pytest

import config
from src import data_loader, landmarks
from src.data_loader import load_toy_graph
from src.preprocessing import prepare_graph


class FakeOSMnx:
    def __init__(self, graph):
        self.graph = graph
        self.calls = []
        # Joining tiles simplifies once and keeps the largest component; identity here.
        self.truncate = SimpleNamespace(largest_component=lambda G: G)

    def simplify_graph(self, G):
        return G

    def graph_from_bbox(self, bbox, **kwargs):
        self.calls.append((bbox, kwargs))
        return self.graph

    def save_graphml(self, G, filepath):
        nx.write_graphml(G, filepath)

    def load_graphml(self, filepath):
        return nx.read_graphml(filepath)


def fake_landmark_data():
    points = [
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
                "name": f"Landmark {node}",
                "area": "mintal",
                "lat": lat,
                "lon": lon,
                "node_ids": {"running": node},
            }
            for i, (node, lat, lon) in enumerate(points)
        ],
        "pairs": {"hilly_demo": ["lm_0", "lm_3"], "flat_test": ["lm_5", "lm_7"]},
    }


@pytest.fixture
def fake_osm(monkeypatch, tmp_path):
    G, _ = prepare_graph(load_toy_graph())
    ox = FakeOSMnx(G)
    monkeypatch.setitem(sys.modules, "osmnx", ox)
    monkeypatch.setattr(config, "DATA_RAW", tmp_path / "raw")
    monkeypatch.setattr(config, "DATA_PROCESSED", tmp_path / "processed")
    monkeypatch.setattr(landmarks, "load_landmarks", fake_landmark_data)
    return ox


def test_ensure_raw_network_caches_and_reloads(fake_osm):
    G = data_loader.ensure_raw_network("mintal", "running")
    graph_path = data_loader.raw_graph_path("mintal", "running")
    metadata_path = data_loader.raw_metadata_path("mintal", "running")

    assert graph_path.exists()
    assert metadata_path.exists()
    tiles = data_loader.split_bbox(config.STUDY_AREAS["mintal"]["bbox"],
                                   config.STUDY_AREAS["mintal"].get("tiles", 1))
    assert len(fake_osm.calls) == len(tiles)  # one request per tile
    assert fake_osm.calls[0][1]["network_type"] == "walk"
    assert fake_osm.calls[0][1]["custom_filter"] == config.RUNNING_CUSTOM_FILTER

    metadata = data_loader.load_raw_metadata("mintal", "running")
    assert metadata["downloaded_on"] == datetime.now(timezone.utc).date().isoformat()
    assert [list(bbox) for bbox, _ in fake_osm.calls] == tiles
    assert metadata["query"]["bbox"] == list(config.STUDY_AREAS["mintal"]["bbox"])
    assert metadata["study_area"]["bbox"] == list(config.STUDY_AREAS["mintal"]["bbox"])
    assert metadata["validation"]["ok"] is True

    cached = data_loader.ensure_raw_network("mintal", "running")
    offline = data_loader.load_raw_network("mintal", "running")
    assert len(fake_osm.calls) == len(tiles)  # served from the cache
    assert cached.number_of_nodes() == G.number_of_nodes()
    assert offline.number_of_edges() == G.number_of_edges()


def test_cache_is_invalidated_when_query_changes(fake_osm, monkeypatch):
    data_loader.ensure_raw_network("mintal", "running")
    first = len(fake_osm.calls)

    old_filter = config.CUSTOM_FILTERS["running"]
    monkeypatch.setitem(config.CUSTOM_FILTERS, "running", old_filter.replace("footway", "path"))
    data_loader.ensure_raw_network("mintal", "running")

    assert len(fake_osm.calls) == 2 * first
    assert data_loader.load_raw_metadata("mintal", "running")["query"]["custom_filter"] != old_filter


def test_download_network_wraps_osm_failures(fake_osm, monkeypatch):
    def fail(*args, **kwargs):
        raise TimeoutError("OSM timed out")

    monkeypatch.setattr(fake_osm, "graph_from_bbox", fail)
    with pytest.raises(data_loader.NetworkDownloadError, match="mintal/running") as exc:
        data_loader.download_network("mintal", "running")

    assert "OSM timed out" in str(exc.value)


def test_split_bbox_covers_the_box_with_overlapping_strips():
    bbox = (125.44, 7.03, 125.54, 7.10)
    assert data_loader.split_bbox(bbox, 1) == [list(bbox)]

    west, east = data_loader.split_bbox(bbox, 2)
    assert west[0] == bbox[0] and east[2] == bbox[2]          # outer edges unchanged
    assert west[1::2] == east[1::2] == [bbox[1], bbox[3]]     # full south-north span
    overlap_deg = west[2] - east[0]
    assert overlap_deg > 0                                    # strips overlap at the seam
    assert overlap_deg * 111_320 * math.cos(math.radians(7.065)) == pytest.approx(
        config.TILE_OVERLAP_M, rel=0.01)


def test_tiled_download_joins_tiles(fake_osm, monkeypatch):
    monkeypatch.setitem(config.STUDY_AREAS["mintal"], "tiles", 3)
    G = data_loader.download_network("mintal", "running")

    assert len(fake_osm.calls) == 3
    assert all(kwargs["simplify"] is False for _, kwargs in fake_osm.calls)  # simplified once, after joining
    assert G.number_of_nodes() == fake_osm.graph.number_of_nodes()


def test_validate_network_rejects_empty_graph():
    with pytest.raises(data_loader.GraphValidationError, match="graph validation failed"):
        data_loader.validate_network(nx.MultiDiGraph())


def test_cli_raw_only_does_not_require_dem(fake_osm):
    result = data_loader.main(["mintal", "running", "--raw-only"])
    assert result == data_loader.raw_graph_path("mintal", "running")
    assert fake_osm.calls


def test_add_elevations_requires_a_dem(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m src.dem"):
        data_loader.add_elevations(nx.MultiDiGraph(), tmp_path / "missing.tif")


def test_build_and_save_writes_processed_report(fake_osm, monkeypatch):
    monkeypatch.setattr(data_loader, "add_elevations", lambda G, dem_path=None: G)

    out = data_loader.main(["mintal", "running"])
    report_path = data_loader.processed_report_path("mintal", "running")

    assert out == data_loader.processed_graph_path("mintal", "running")
    assert out.exists()
    assert report_path.exists()
    with open(report_path) as f:
        report = json.load(f)
    assert report["schema_version"] == config.PROCESSED_CACHE_SCHEMA
    assert report["validation"]["ok"] is True
    assert report["raw_network"]["downloaded_on"]


def test_persisted_processed_and_toy_datasets_load_offline():
    toy = data_loader.load_toy_graph()
    assert toy.number_of_nodes() > 0
    assert toy.number_of_edges() > 0

    prepared, _ = prepare_graph(toy)
    with open(config.TOY_GRAPH) as f:
        fixture = json.load(f)
    flat_ids = fixture["flat_section"]["node_ids"]
    limit = fixture["flat_section"]["grade_limit"]
    flat_grades = [
        abs(edge["grade"])
        for u, v, edge in prepared.edges(data=True)
        if u in flat_ids and v in flat_ids
    ]
    assert flat_grades
    assert max(flat_grades) <= limit

    for activity in config.NETWORK_TYPE:
        loaded = data_loader.load_processed("mintal", activity)
        assert loaded.number_of_nodes() > 0
        assert loaded.number_of_edges() > 0
        node = next(iter(loaded.nodes.values()))
        assert isinstance(node["elevation"], float)
        assert isinstance(node["elevation_filled"], bool)
        edge = next(iter(loaded.edges(data=True)))[2]
        assert isinstance(edge["rise"], float)
        assert isinstance(edge["grade"], float)
        assert isinstance(edge["grade_clipped"], bool)


def test_load_processed_restores_attribute_types(tmp_path, monkeypatch):
    import osmnx as ox

    monkeypatch.setattr(config, "DATA_PROCESSED", tmp_path)
    G, report = prepare_graph(load_toy_graph())
    G = nx.relabel_nodes(G, {node: i for i, node in enumerate(G.nodes)})
    report["schema_version"] = config.PROCESSED_CACHE_SCHEMA
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    out = data_loader.processed_graph_path("mintal", "running")
    ox.save_graphml(G, out)
    with open(data_loader.processed_report_path("mintal", "running"), "w") as f:
        json.dump(report, f)

    loaded = data_loader.load_processed("mintal", "running")
    filled_node = next(n for n, d in loaded.nodes(data=True) if d["elevation_filled"])
    assert isinstance(loaded.nodes[filled_node]["elevation"], float)
    assert loaded.nodes[filled_node]["elevation_filled"] is True
    edge = next(iter(loaded.edges(data=True)))[2]
    assert isinstance(edge["rise"], float)
    assert isinstance(edge["grade"], float)
    assert isinstance(edge["grade_clipped"], bool)

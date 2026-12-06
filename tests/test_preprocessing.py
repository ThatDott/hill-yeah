import networkx as nx

import config
from src.data_loader import load_toy_graph
from src.preprocessing import find_missing_elevations, prepare_graph


def _small_graph(elevations, lengths=None):
    G = nx.MultiDiGraph()
    for i, elevation in enumerate(elevations):
        G.add_node(i, x=125.5 + i * 0.003, y=7.09, elevation=elevation)
    lengths = lengths or {}
    for (u, v), length in lengths.items():
        G.add_edge(u, v, length=length)
        G.add_edge(v, u, length=length)
    return G


def test_nonfinite_elevations_are_interpolated():
    lengths = {(0, 1): 100.0, (1, 2): 100.0, (2, 3): 100.0, (3, 4): 100.0}
    G = _small_graph([10.0, None, float("nan"), None, 50.0], lengths)
    G.nodes[1]["elevation"] = None

    G, report = prepare_graph(G)

    assert find_missing_elevations(G) == []
    assert G.nodes[1]["elevation"] == 10.0
    assert G.nodes[1]["elevation_filled"] is True
    assert G.nodes[1]["elevation_source"] == "interpolated"
    assert G.nodes[2]["elevation"] == 30.0
    assert G.nodes[3]["elevation"] == 50.0
    assert report["missing_elevations"] == 3
    assert report["filled_elevations"] == 3


def test_unfillable_nodes_are_removed_and_reported():
    G = _small_graph([None, 10.0], {(0, 1): 100.0})
    G.add_node("iso", x=125.5, y=7.09, elevation=float("inf"))

    G, report = prepare_graph(G)

    assert "iso" not in G
    assert G.nodes[0]["elevation"] == 10.0
    assert report["unfillable_nodes"] == ["iso"]
    assert report["unfillable_removed"] == 1


def test_distance_fallback_and_grade_anomalies_are_reported():
    G = _small_graph([0.0, 200.0, 400.0], {(0, 1): 0.0, (1, 2): 1.0})

    G, report = prepare_graph(G)

    climb = next(iter(G.get_edge_data(0, 1).values()))
    steep = next(iter(G.get_edge_data(1, 2).values()))
    assert climb["distance_m"] > config.MIN_RELIABLE_EDGE_M
    assert climb["grade_raw"] > config.GRADE_CLIP
    assert climb["grade"] == config.GRADE_CLIP
    assert steep["grade_raw"] > config.GRADE_ANOMALY_LIMIT
    assert steep["grade"] == config.GRADE_CLIP
    assert report["distances_fallback"] == 2
    assert report["grades_clipped"] == 4
    reasons = [item["reasons"] for item in report["grade_anomalies"]]
    assert any("length_fallback" in item for item in reasons)
    assert any("short_edge" in item and "steep_grade" in item for item in reasons)


def test_prepare_graph_is_deterministic():
    first, first_report = prepare_graph(load_toy_graph())
    second, second_report = prepare_graph(load_toy_graph())

    assert first_report == second_report
    for u, v, k, data in first.edges(keys=True, data=True):
        assert data == second.edges[u, v, k]


def test_toy_missing_elevation_is_filled():
    """The toy file leaves node N without an elevation on purpose."""
    G, report = prepare_graph(load_toy_graph())
    assert report["missing_elevations"] == 1
    assert G.nodes["N"]["elevation_filled"] is True
    assert G.nodes["N"]["elevation"] is not None


def test_grade_is_directed(toy):
    """The same road climbs one way and descends the other by the same amount."""
    up = next(iter(toy.get_edge_data("S", "H1").values()))
    down = next(iter(toy.get_edge_data("H1", "S").values()))
    assert up["rise"] > 0 and down["rise"] < 0
    assert abs(up["rise"] + down["rise"]) < 1e-9

"""Checks on the toy data, preprocessing and the NetworkX baseline (should pass from day 1)."""
from src.baseline import shortest_distance_route
from src.data_loader import load_toy_graph
from src.preprocessing import prepare_graph


def test_missing_elevation_is_filled():
    G, report = prepare_graph(load_toy_graph())
    assert report["missing_elevations"] == 1
    assert G.nodes["N"]["elevation_filled"] is True
    assert G.nodes["N"]["elevation"] is not None


def test_grade_is_directed(toy):
    up = next(iter(toy.get_edge_data("S", "H1").values()))
    down = next(iter(toy.get_edge_data("H1", "S").values()))
    assert up["rise"] > 0 and down["rise"] < 0
    assert abs(up["rise"] + down["rise"]) < 1e-9


def test_shortest_distance_baseline(toy):
    route = shortest_distance_route(toy, "S", "G")
    assert route.path == ["S", "H1", "H2", "G"]
    assert 670 < route.cost < 680


def test_baseline_unreachable(toy):
    route = shortest_distance_route(toy, "S", "X")
    assert route.path is None and route.cost == float("inf")

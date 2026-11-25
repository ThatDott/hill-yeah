"""Hill penalty, edge cost, and the fixed hill-weight settings."""
import math

import pytest

import config
from src.baseline import dijkstra_route, shortest_distance_route
from src.cost_function import hill_penalty, make_cost_fn

NAN, INF = math.nan, math.inf
BAD_NUMBERS = [None, "0.1", "steep", True, NAN, INF, -INF]
GRADES = [-0.3, -0.05, 0.0, 0.01, 0.05, 0.1, 0.3]
WEIGHTS = [0, 0.5, 1, 2, 5, 10]


def edge(grade, length=100.0):
    return {"length": length, "grade": grade}


@pytest.mark.parametrize("w", [0, 0.5, 2, 10])
def test_cost_never_below_length(toy, w):
    cost = make_cost_fn(w)
    for _, _, d in toy.edges(data=True):
        assert cost(d) >= d["length"] - 1e-9


def test_w_zero_is_plain_distance(toy):
    cost = make_cost_fn(0)
    for _, _, d in toy.edges(data=True):
        assert abs(cost(d) - d["length"]) < 1e-9


def test_uphill_costs_more_than_downhill(toy):
    cost = make_cost_fn(5)
    up = next(iter(toy.get_edge_data("S", "H1").values()))
    down = next(iter(toy.get_edge_data("H1", "S").values()))
    assert cost(up) > cost(down)


@pytest.mark.parametrize("grade", [-0.3, -0.01, 0.0])
def test_no_penalty_when_flat_or_downhill(grade):
    assert hill_penalty(grade) == 0
    for w in WEIGHTS:
        assert make_cost_fn(w)(edge(grade)) == 100.0


@pytest.mark.parametrize("grade", [0.01, 0.1, 0.3])
def test_uphill_penalty_is_the_grade(grade):
    assert hill_penalty(grade) == pytest.approx(grade)


def test_cost_formula():
    # 200 m at 10% climbs 20 m; at w = 5 that is worth 100 extra metres.
    assert make_cost_fn(5)(edge(0.1, length=200.0)) == pytest.approx(300.0)


@pytest.mark.parametrize("w", WEIGHTS)
def test_cost_is_monotonic_in_grade(w):
    costs = [make_cost_fn(w)(edge(g)) for g in GRADES]
    assert costs == sorted(costs)
    if w > 0:
        uphill = [c for c, g in zip(costs, GRADES) if g >= 0]
        assert len(set(uphill)) == len(uphill)


def test_uphill_cost_strictly_increases_with_weight():
    costs = [make_cost_fn(w)(edge(0.1)) for w in WEIGHTS]
    assert all(a < b for a, b in zip(costs, costs[1:]))


def test_configured_settings():
    assert set(config.HILL_WEIGHTS) == {"distance_only", "low", "high"}
    assert config.HILL_WEIGHTS["distance_only"] == 0
    costs = {name: make_cost_fn(w) for name, w in config.HILL_WEIGHTS.items()}
    up, down = edge(0.1), edge(-0.1)
    assert up["length"] == costs["distance_only"](up)
    assert costs["distance_only"](up) < costs["low"](up) < costs["high"](up)
    assert {c(down) for c in costs.values()} == {down["length"]}


@pytest.mark.parametrize("w", [0, 5])
@pytest.mark.parametrize("grade", BAD_NUMBERS)
def test_invalid_grade_raises(w, grade):
    with pytest.raises(ValueError, match="grade"):
        make_cost_fn(w)(edge(grade))


@pytest.mark.parametrize("w", [0, 5])
def test_missing_grade_raises(w):
    with pytest.raises(ValueError, match="grade"):
        make_cost_fn(w)({"length": 100.0})


@pytest.mark.parametrize("w", BAD_NUMBERS + [-1, -0.001])
def test_invalid_weight_raises(w):
    with pytest.raises(ValueError, match="hill weight"):
        make_cost_fn(w)


def test_dijkstra_at_zero_weight_matches_shortest_distance(toy):
    path, cost = dijkstra_route(toy, "S", "G", make_cost_fn(0))
    base_path, base_length = shortest_distance_route(toy, "S", "G")
    assert path == base_path
    assert cost == pytest.approx(base_length)


def test_dijkstra_with_large_weight_avoids_hill(toy):
    path, _ = dijkstra_route(toy, "S", "G", make_cost_fn(50))
    assert "H1" not in path

"""Red until src/cost_function.py is implemented."""
import pytest

from src.cost_function import make_cost_fn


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

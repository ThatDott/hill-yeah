"""Red until src/astar.py and src/cost_function.py are implemented."""
import itertools

import pytest

from src.astar import astar, straight_line_heuristic, zero_heuristic
from src.baseline import dijkstra_route
from src.cost_function import make_cost_fn

W_VALUES = [0, 1, 5, 20]


def _connected_pairs(G):
    nodes = [n for n in G.nodes if n not in ("X", "Y")]
    return list(itertools.permutations(nodes, 2))


@pytest.mark.parametrize("w", W_VALUES)
def test_astar_matches_dijkstra_cost(toy, w):
    cost_fn = make_cost_fn(w)
    for s, t in _connected_pairs(toy):
        res = astar(toy, s, t, cost_fn, straight_line_heuristic)
        oracle = dijkstra_route(toy, s, t, cost_fn).cost
        assert res.cost == pytest.approx(oracle), (s, t, w)
        assert res.path[0] == s and res.path[-1] == t
        for u, v in zip(res.path[:-1], res.path[1:]):
            assert toy.has_edge(u, v)


@pytest.mark.parametrize("w", W_VALUES)
def test_heuristic_is_admissible(toy, w):
    cost_fn = make_cost_fn(w)
    for n, t in _connected_pairs(toy):
        true_cost = dijkstra_route(toy, n, t, cost_fn).cost
        assert straight_line_heuristic(toy, n, t) <= true_cost + 1e-9


def test_astar_expands_no_more_than_ucs(toy):
    cost_fn = make_cost_fn(5)
    a = astar(toy, "S", "G", cost_fn, straight_line_heuristic)
    u = astar(toy, "S", "G", cost_fn, zero_heuristic)
    assert a.expanded <= u.expanded


def test_hill_weight_changes_route(toy):
    flat_lover = astar(toy, "S", "G", make_cost_fn(50), straight_line_heuristic)
    assert "H1" not in flat_lover.path  # big w should avoid the hill


def test_start_equals_goal(toy):
    res = astar(toy, "S", "S", make_cost_fn(5), straight_line_heuristic)
    assert res.path == ["S"] and res.cost == 0


def test_unreachable(toy):
    res = astar(toy, "S", "X", make_cost_fn(5), straight_line_heuristic)
    assert res.path is None and res.cost == float("inf")

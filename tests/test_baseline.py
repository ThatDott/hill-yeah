"""Dijkstra, uniform-cost search and distance-only baselines (issue #8)."""
import itertools
import math

import networkx as nx
import pytest

from src.baseline import dijkstra_route, shortest_distance_route, ucs_route
from src.cost_function import make_cost_fn
from src.graph_builder import path_edges, path_length_m

WEIGHTS = [0, 1, 5, 50]
SEARCHES = [dijkstra_route, ucs_route]


def distance_only(G, source, target, _cost_fn=None):
    """Give shortest_distance_route the same signature as the cost-based searches."""
    return shortest_distance_route(G, source, target)


ALL_ROUTES = SEARCHES + [distance_only]


def length(edge):
    return edge["length"]


def multigraph(*edges):
    G = nx.MultiDiGraph()
    for u, v, metres in edges:
        G.add_edge(u, v, length=metres, grade=0.0)
    return G


def assert_valid_path(G, result, source, target, cost_fn):
    assert result.path[0] == source and result.path[-1] == target
    assert all(G.has_edge(u, v) for u, v in zip(result.path, result.path[1:]))
    total = sum(cost_fn(e) for e in path_edges(G, result.path, cost_fn))
    assert result.cost == pytest.approx(total)


# --- toy network: agreement and optimality ---------------------------------------------

@pytest.mark.parametrize("w", WEIGHTS)
def test_dijkstra_and_ucs_agree_on_every_toy_pair(toy, w):
    cost_fn = make_cost_fn(w)
    for s, t in itertools.product(toy.nodes, repeat=2):
        d = dijkstra_route(toy, s, t, cost_fn)
        u = ucs_route(toy, s, t, cost_fn)
        assert (d.path is None) == (u.path is None), (s, t)
        assert d.cost == pytest.approx(u.cost), (s, t)
        assert d.expanded == u.expanded, (s, t)
        if d.path is not None:
            assert_valid_path(toy, d, s, t, cost_fn)
            assert_valid_path(toy, u, s, t, cost_fn)


@pytest.mark.parametrize("w", WEIGHTS)
@pytest.mark.parametrize("search", SEARCHES)
def test_cost_is_optimal_by_exhaustive_search(toy, search, w):
    cost_fn = make_cost_fn(w)
    for s, t in itertools.permutations(toy.nodes, 2):
        totals = [
            sum(cost_fn(e) for e in path_edges(toy, p, cost_fn))
            for p in nx.all_simple_paths(toy, s, t)
        ]
        assert search(toy, s, t, cost_fn).cost == pytest.approx(min(totals, default=math.inf))


@pytest.mark.parametrize("search", SEARCHES)
@pytest.mark.parametrize("w, path, cost", [
    (1, ["S", "H1", "H2", "G"], 715.3),
    (50, ["S", "F1", "F2", "F3", "G"], 1074.6),
])
def test_known_toy_routes(toy, search, w, path, cost):
    result = search(toy, "S", "G", make_cost_fn(w))
    assert result.path == path
    assert result.cost == pytest.approx(cost)
    assert result.runtime_s > 0


# --- distance-only ---------------------------------------------------------------------

def test_distance_only_returns_shortest_route(toy):
    result = shortest_distance_route(toy, "S", "G")
    assert result.path == ["S", "H1", "H2", "G"]
    assert result.cost == pytest.approx(675.3)
    assert result.cost == pytest.approx(path_length_m(toy, result.path))


def test_distance_only_matches_zero_hill_weight(toy):
    for s, t in itertools.permutations(toy.nodes, 2):
        expected = shortest_distance_route(toy, s, t).cost
        for search in SEARCHES:
            assert search(toy, s, t, make_cost_fn(0)).cost == pytest.approx(expected)


def test_distance_only_ignores_grade(toy):
    for *_, edge in toy.edges(data=True):
        del edge["grade"]
    assert shortest_distance_route(toy, "S", "G").cost == pytest.approx(675.3)


# --- expanded nodes --------------------------------------------------------------------

@pytest.mark.parametrize("search", SEARCHES)
@pytest.mark.parametrize("w, target, expanded", [
    (5, "G", 9), (50, "G", 4), (5, "X", 10), (5, "S", 0),
])
def test_expanded_counts(toy, search, w, target, expanded):
    assert search(toy, "S", target, make_cost_fn(w)).expanded == expanded


@pytest.mark.parametrize("search", SEARCHES)
def test_target_and_dead_ends_are_not_counted(search):
    G = multigraph(("A", "dead", 1), ("A", "B", 2), ("B", "A", 2), ("B", "C", 2))
    result = search(G, "A", "C", length)
    assert result.path == ["A", "B", "C"]
    assert result.expanded == 2  # A and B


# --- edge cases ------------------------------------------------------------------------

@pytest.mark.parametrize("route", ALL_ROUTES)
def test_start_equals_target(toy, route):
    result = route(toy, "S", "S", make_cost_fn(5))
    assert (result.path, result.cost, result.expanded) == (["S"], 0.0, 0)


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_unreachable_target(toy, route):
    result = route(toy, "S", "X", make_cost_fn(5))
    assert result.path is None
    assert result.cost == math.inf
    assert result.expanded == 10


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_one_way_edges_are_respected(route):
    G = multigraph(("A", "B", 1))
    assert route(G, "A", "B", length).path == ["A", "B"]
    assert route(G, "B", "A", length).path is None


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_cheapest_parallel_edge_is_used(route):
    G = multigraph(("A", "B", 10), ("A", "B", 4), ("A", "B", 7))
    assert route(G, "A", "B", length).cost == 4


@pytest.mark.parametrize("search", SEARCHES)
def test_cheapest_parallel_edge_depends_on_the_cost_function(search):
    G = nx.MultiDiGraph()
    G.add_edge("A", "B", length=100.0, grade=0.2)   # short and steep
    G.add_edge("A", "B", length=130.0, grade=0.0)   # long and flat
    assert search(G, "A", "B", make_cost_fn(0)).cost == pytest.approx(100)
    assert search(G, "A", "B", make_cost_fn(5)).cost == pytest.approx(130)


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_self_loops_and_zero_length_edges(route):
    G = multigraph(("A", "A", 0), ("A", "B", 0), ("B", "B", 5), ("B", "C", 3))
    result = route(G, "A", "C", length)
    assert result.path == ["A", "B", "C"]
    assert result.cost == 3


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_later_cheaper_path_replaces_first_discovery(route):
    # C is first seen through the direct 10 m edge, then improved through B.
    G = multigraph(("A", "C", 10), ("A", "B", 2), ("B", "C", 3), ("C", "D", 1))
    assert route(G, "A", "C", length).path == ["A", "B", "C"]
    result = route(G, "A", "D", length)
    assert result.path == ["A", "B", "C", "D"]
    assert result.cost == 6


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_equal_costs_with_incomparable_node_ids(route):
    G = multigraph(("A", 1, 1), ("A", (2,), 1), (1, "Z", 1), ((2,), "Z", 1))
    assert route(G, "A", "Z", length).cost == 2


# --- invalid input ---------------------------------------------------------------------

@pytest.mark.parametrize("route", ALL_ROUTES)
@pytest.mark.parametrize("source, target, which", [
    ("nope", "G", "source"), ("S", "nope", "target"), ("nope", "nope", "source"),
    (None, "G", "source"), ("S", None, "target"),
])
def test_unknown_node_raises(toy, route, source, target, which):
    with pytest.raises(ValueError, match=f"{which} node .* not in the graph"):
        route(toy, source, target, length)


@pytest.mark.parametrize("route", ALL_ROUTES)
def test_empty_graph_raises(route):
    with pytest.raises(ValueError, match="source node"):
        route(nx.MultiDiGraph(), "A", "B", length)


@pytest.mark.parametrize("route", ALL_ROUTES)
@pytest.mark.parametrize("graph_type", [nx.Graph, nx.DiGraph, nx.MultiGraph])
def test_wrong_graph_type_raises(route, graph_type):
    G = graph_type()
    G.add_edge("A", "B", length=1.0)
    with pytest.raises(ValueError, match="directed multigraph"):
        route(G, "A", "B", length)


@pytest.mark.parametrize("search", SEARCHES)
@pytest.mark.parametrize("bad", [None, math.nan, math.inf, -1.0])
@pytest.mark.parametrize("lengths", [(0,), (5, 0), (0, 5)])  # 0 marks the bad parallel edge
def test_invalid_edge_cost_raises(search, bad, lengths):
    G = multigraph(*(("A", "B", m) for m in lengths))
    with pytest.raises(ValueError, match="'A' -> 'B' must be a finite number >= 0"):
        search(G, "A", "B", lambda e: bad if e["length"] == 0 else e["length"])


@pytest.mark.parametrize("search", SEARCHES)
def test_missing_grade_raises(toy, search):
    del toy.edges["S", "H1", 0]["grade"]
    with pytest.raises(ValueError, match="grade"):
        search(toy, "S", "G", make_cost_fn(1))


def test_distance_only_missing_length_raises(toy):
    del toy.edges["S", "H1", 0]["length"]
    with pytest.raises(ValueError, match="'S' -> 'H1'"):
        shortest_distance_route(toy, "S", "G")

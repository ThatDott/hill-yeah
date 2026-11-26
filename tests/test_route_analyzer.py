"""Route feature extraction on hand-crafted routes with known answers."""
import networkx as nx
import pytest

from src.astar import astar, straight_line_heuristic
from src.baseline import shortest_distance_route
from src.cost_function import make_cost_fn
from src.route_analyzer import STEEP_GRADE, SUSTAIN_WINDOW_M, analyze_route


def line_route(*segments):
    """Graph 0 -> 1 -> 2 ... with one edge per (length_m, grade) segment, plus its path."""
    G = nx.MultiDiGraph()
    for i, (length, grade) in enumerate(segments):
        G.add_edge(i, i + 1, length=length, grade=grade)
    return G, list(range(len(segments) + 1))


def features_of(*segments):
    G, path = line_route(*segments)
    return analyze_route(G, path, "running")


def test_zero_length_route_is_all_zero():
    G = nx.MultiDiGraph()
    G.add_node("A")
    f = analyze_route(G, ["A"], "running")
    assert f.distance_km == f.elevation_gain_m == 0
    assert f.max_sustained_grade == f.steep_share == 0


def test_empty_path_is_rejected():
    with pytest.raises(ValueError):
        analyze_route(nx.MultiDiGraph(), [], "running")


def test_flat_route():
    f = features_of((600, 0.0), (400, 0.0))
    assert f.distance_km == pytest.approx(1.0)
    assert f.elevation_gain_m == 0
    assert f.max_sustained_grade == 0
    assert f.steep_share == 0


def test_gain_counts_only_uphill():
    # +10 m, -10 m, +5 m
    f = features_of((100, 0.10), (100, -0.10), (100, 0.05))
    assert f.elevation_gain_m == pytest.approx(15.0)


def test_route_shorter_than_window_uses_overall_grade():
    assert SUSTAIN_WINDOW_M > 150
    f = features_of((100, 0.10), (50, 0.0))
    assert f.max_sustained_grade == pytest.approx(10 / 150)


def test_sustained_window_spans_two_climbing_edges():
    # The best 200 m window covers both climbs exactly: (12 + 6) m / 200 m.
    f = features_of((400, 0.0), (100, 0.12), (100, 0.06), (400, 0.0))
    assert f.max_sustained_grade == pytest.approx(18 / 200)


def test_sustained_window_inside_one_long_edge():
    # The window must be placed mid-edge, which exercises interpolation.
    f = features_of((500, 0.0), (300, 0.10), (500, 0.0))
    assert f.max_sustained_grade == pytest.approx(0.10)


def test_short_steep_spike_is_averaged_out():
    # A 20 m wall at 30% climbs only 6 m inside any 200 m window.
    f = features_of((500, 0.0), (20, 0.30), (500, 0.0))
    assert f.max_sustained_grade == pytest.approx(6 / 200)


def test_downhill_route_has_no_sustained_climb():
    f = features_of((300, -0.05), (300, -0.02))
    assert f.max_sustained_grade == 0
    assert f.elevation_gain_m == 0


def test_steep_share_threshold_is_inclusive():
    f = features_of((100, STEEP_GRADE), (300, STEEP_GRADE - 0.01))
    assert f.steep_share == pytest.approx(0.25)


def test_cost_fn_selects_the_parallel_edge_actually_used():
    G = nx.MultiDiGraph()
    G.add_edge("A", "B", length=100, grade=0.20)  # short but steep
    G.add_edge("A", "B", length=150, grade=0.0)   # longer but flat
    assert analyze_route(G, ["A", "B"]).distance_km == pytest.approx(0.100)
    hilly_cost = make_cost_fn(5.0)  # steep edge costs 100 * (1 + 5 * 0.2) = 200 > 150
    assert analyze_route(G, ["A", "B"], cost_fn=hilly_cost).distance_km == pytest.approx(0.150)


def test_same_analyzer_for_both_route_types(toy):
    cost_fn = make_cost_fn(5.0)
    shortest = shortest_distance_route(toy, "S", "G")
    hill_aware = astar(toy, "S", "G", cost_fn, straight_line_heuristic)

    f_short = analyze_route(toy, shortest.path, "running")
    f_hill = analyze_route(toy, hill_aware.path, "running", cost_fn)

    # Both routes go through the same analyzer; the hill-aware one can only be longer.
    assert f_hill.distance_km >= f_short.distance_km - 1e-9
    for f in (f_short, f_hill):
        assert f.distance_km > 0
        assert 0 <= f.steep_share <= 1
        assert f.max_sustained_grade >= 0

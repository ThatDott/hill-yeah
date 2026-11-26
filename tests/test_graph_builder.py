import math

import networkx as nx
import pytest

import config

from src import data_loader
from src.graph_builder import edge_options, nearest_node, path_edges, path_length_m
from src.preprocessing import prepare_graph


def test_nearest_node_uses_geographic_distance():
    graph = nx.MultiDiGraph()
    graph.add_node("near", x=125.501, y=7.09)
    graph.add_node("far", x=125.51, y=7.09)

    assert nearest_node(graph, 7.09001, 125.501) == "near"


def test_nearest_node_rejects_empty_graph():
    with pytest.raises(ValueError, match="empty graph"):
        nearest_node(nx.MultiDiGraph(), 7.09, 125.501)


def test_edge_options_returns_each_parallel_edge_and_empty_for_missing_hop():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", length=10.0, grade=0.01)
    graph.add_edge("A", "B", length=5.0, grade=0.02)

    options = edge_options(graph, "A", "B")
    assert len(options) == 2
    assert {edge["length"] for edge in options} == {5.0, 10.0}
    assert edge_options(graph, "B", "A") == []


def test_path_helpers_select_edges_by_weight_and_shortest_distance():
    graph = nx.MultiDiGraph()
    graph.add_edge("A", "B", length=10.0, grade=0.01, choice="long-flat")
    graph.add_edge("A", "B", length=5.0, grade=0.05, choice="short-steep")
    graph.add_edge("B", "C", length=3.0, grade=0.02, choice="middle")

    selected = path_edges(graph, ["A", "B", "C"], lambda edge: edge["grade"])
    assert [edge["choice"] for edge in selected] == ["long-flat", "middle"]
    assert path_length_m(graph, ["A", "B", "C"]) == pytest.approx(8.0)
    assert path_length_m(graph, ["A"]) == 0.0


def _assert_prepared_graph_contract(graph):
    assert isinstance(graph, nx.MultiDiGraph)
    assert graph.number_of_nodes() > 0
    assert graph.number_of_edges() > 0

    for _, node in graph.nodes(data=True):
        assert all(math.isfinite(float(node[name])) for name in ("x", "y", "elevation"))

    for _, _, edge in graph.edges(data=True):
        assert {"length", "distance_m", "rise", "grade"} <= edge.keys()
        assert all(
            math.isfinite(float(edge[name]))
            for name in ("length", "distance_m", "rise", "grade")
        )
        assert edge["length"] == pytest.approx(edge["distance_m"])


def test_prepared_toy_and_processed_graphs_share_contract(toy):
    _assert_prepared_graph_contract(toy)

    for activity in config.NETWORK_TYPE:
        _assert_prepared_graph_contract(data_loader.load_processed("mintal", activity))


def test_preprocessing_preserves_optional_edge_geometry():
    graph = data_loader.load_toy_graph()
    edge = next(iter(graph.edges(keys=True)))
    geometry = object()
    graph.edges[edge]["geometry"] = geometry

    prepared, _ = prepare_graph(graph)

    assert prepared.edges[edge]["geometry"] is geometry

"""Issue #10: A* must return the same optimal cost as UCS and NetworkX Dijkstra."""
import csv
import json
import math
import random

import pytest

import config
from src import evaluation
from src.evaluation import ALGORITHMS, all_pairs, compare_pair, landmark_pairs
from src.cost_function import make_cost_fn

PENALTIES = list(config.HILL_WEIGHTS.items())
# Mintal pairs checked per hill setting in the test suite. The full set is checked by
# `python -m src.evaluation optimality`, which writes results/.
MINTAL_SAMPLE = 100


def _assert_valid_path(G, path, s, t):
    assert path[0] == s and path[-1] == t
    for u, v in zip(path[:-1], path[1:]):
        assert G.has_edge(u, v)


@pytest.mark.parametrize("penalty,w", PENALTIES)
def test_all_algorithms_agree_on_every_toy_pair(toy, penalty, w):
    cost_fn = make_cost_fn(w)
    for s, t, _ in all_pairs(toy):
        results = {name: fn(toy, s, t, cost_fn) for name, fn in ALGORITHMS.items()}
        oracle = results["dijkstra"].cost
        for name, res in results.items():
            assert evaluation.costs_equal(res.cost, oracle), (name, s, t, w)
            if math.isinf(oracle):
                assert res.path is None
            else:
                _assert_valid_path(toy, res.path, s, t)
        assert results["astar"].expanded <= results["astar_h0"].expanded, (s, t, w)
        # A* with h = 0 is uniform-cost search, and both count expansions the same way.
        assert results["astar_h0"].expanded == results["ucs"].expanded, (s, t, w)


@pytest.fixture(scope="module", params=sorted(config.NETWORK_TYPE))
def mintal(request):
    pytest.importorskip("osmnx")
    from src import data_loader

    try:
        G = data_loader.load_processed("mintal", request.param)
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    return request.param, G, landmark_pairs(G, "mintal", request.param)


def test_mintal_landmark_pairs_cover_named_pairs(mintal):
    _, _, pairs = mintal
    assert len(pairs) >= 50
    assert {label for *_, label in pairs} >= {"hilly_demo", "flat_test"}


@pytest.mark.parametrize("penalty,w", PENALTIES)
def test_all_algorithms_agree_on_mintal_landmark_pairs(mintal, penalty, w):
    activity, G, pairs = mintal
    named = [p for p in pairs if p[2]]
    others = [p for p in pairs if not p[2]]
    sample = random.Random(config.RANDOM_SEED).sample(others, min(MINTAL_SAMPLE, len(others)))
    for s, t, label in named + sample:
        row = compare_pair(G, s, t, w, repeats=1, graph=f"mintal_{activity}", penalty=penalty)
        assert row["costs_equal"], row
        assert row["expanded_astar"] <= row["expanded_astar_h0"], (s, t, label, w)


def test_compare_pair_flags_a_discrepancy(toy, monkeypatch):
    broken = dict(ALGORITHMS, astar=lambda G, s, t, c: ALGORITHMS["astar"](G, s, t, lambda e: 2 * c(e)))
    monkeypatch.setattr(evaluation, "ALGORITHMS", broken)
    row = compare_pair(toy, "S", "G", 1.0, repeats=1)
    assert not row["costs_equal"] and row["max_abs_cost_diff"] > 0


def test_save_results_writes_csv_and_summary(toy, tmp_path):
    graphs = {"toy": (toy, all_pairs(toy))}
    rows = evaluation.run_optimality_validation(graphs, repeats=1)
    summary = evaluation.summarize(rows)
    csv_path, json_path = evaluation.save_results(rows, summary, tmp_path)

    with open(csv_path) as f:
        assert len(list(csv.DictReader(f))) == len(rows) == len(PENALTIES) * len(all_pairs(toy))
    saved = json.loads(json_path.read_text())
    assert saved["total_discrepancies"] == 0
    assert {e["penalty"] for e in saved["results"]} == set(config.HILL_WEIGHTS)
    assert sum(e["pairs"] for e in saved["results"]) == len(rows)

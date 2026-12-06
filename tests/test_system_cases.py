"""Issue #19: the documented system test cases (src/test_cases.py) on the real Mintal map."""
import pytest

from src.test_cases import CASES, case_row, run_case


@pytest.fixture(scope="module")
def mintal():
    pytest.importorskip("osmnx")
    from src import data_loader, landmarks

    try:
        G = data_loader.load_processed("mintal", "running")
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    return G, landmarks.load_landmarks()


def test_case_list_covers_every_kind():
    kinds = [case.kind for case in CASES]
    assert 10 <= len(CASES) <= 15
    assert {"normal", "edge", "failure"} == set(kinds)
    assert len({case.id for case in CASES}) == len(CASES)


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_system_case(mintal, case):
    G, data = mintal
    _, outcome = run_case(G, data, case)
    row = case_row(case, outcome)
    assert row["passed"], f"{case.id} expected: {case.expected}\n  actual: {row['actual']}"


def test_altered_cases_leave_the_shared_graph_untouched(mintal):
    G, data = mintal
    nodes, edges = G.number_of_nodes(), G.number_of_edges()
    for case in CASES:
        if case.setup:
            run_case(G, data, case)
    assert (G.number_of_nodes(), G.number_of_edges()) == (nodes, edges)
